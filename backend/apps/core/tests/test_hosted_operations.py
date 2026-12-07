"""``backend/deploy/ops.py``, the hosted stack's operations, tested with a fake Docker (CallReady S3-4a).

The script is the runbook's secrets, pre-start check, start, backup, restore and scheduled-command
steps (``docs/deployment.md``). The suite starts no Docker: every test gives the script a fake runner
that answers each ``docker compose`` command the way the stack would, records the commands, and
writes the bytes a dump or a tar would have written. Every test points the script at a temporary
``deploy/.env`` and a temporary pause marker, never the real ones. S3-4a's proving run ran the same
script against the throwaway stack (C-22, "the proving run").

What these tests hold the script to, beyond its happy paths:

- every Docker call names the stack's project and file; only seven subcommands exist, each in one
  fixed form; none of `down`, `rm`, `stop`, `restart`, `kill`, `volume` or `prune` can be run, and
  nothing it runs removes a volume or a network;
- every subcommand that calls Docker refuses a CALLREADY_ or COMPOSE_ session variable before any
  Docker call, and a set whose fingerprint does not name the database container's database, or
  count the dump's tables, is never kept, verified or restored (the security review's N1, round 2);
- ``up`` starts nothing unless the pre-start check passes (the security review's S-M1), and the
  check refuses session variables, unsafe ``deploy/.env`` lines and unsafe Caddy values (C-5, C-6);
- a backup takes its fingerprint inside the pause, leaves the credential tables' rows out of the
  dump, and unpauses the server even when the copy fails (A-10, C-3, C-8);
- a set is refused unless its manifest lists exactly its three files and names its own folder, and
  every tar is read to its end with nothing hidden after it (S-M2, C-1);
- a restore writes nothing unless the target matches (D-131) and is empty, extracts only the
  checked copy of each tar, and signs everyone out straight after the database is loaded (C-1);
- nothing it prints or writes holds a secret, an address or a file name from the media folder.

No endpoint is involved, so no dual-role case is owed.
"""

import ast
import datetime
import importlib.util
import io
import json
import os
import sys
import tarfile
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from django.conf import settings

DEPLOY = Path(settings.BASE_DIR) / "deploy"


def load_ops():
    spec = importlib.util.spec_from_file_location("callready_deploy_ops", DEPLOY / "ops.py")
    module = importlib.util.module_from_spec(spec)
    # A dataclass looks its module up in sys.modules while the class is made.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ops = load_ops()

CLOCK = datetime.datetime(2026, 12, 7, 16, 30, 0, tzinfo=datetime.timezone.utc)
SECRET_IN_CONFIG = "a-secret-the-config-output-carries-7Q3"
SECRET_IN_ENV = "a-secret-value-in-deploy-env-7Q3"
PERSONAL_FILE_NAME = "Resume-of-a-person-7Q3.pdf"


# --- Tars -------------------------------------------------------------------------------------------------


def raw_member(name, data=b"", kind=tarfile.REGTYPE, linkname=""):
    """One member's header and data, as a tar writer lays them out, with no end-of-archive blocks."""
    info = tarfile.TarInfo(name)
    info.type = kind
    info.linkname = linkname
    info.size = len(data) if kind in (tarfile.REGTYPE, tarfile.AREGTYPE) else 0
    if kind == tarfile.DIRTYPE:
        info.mode = 0o755
    padding = (512 - len(data) % 512) % 512 if info.size else 0
    return info.tobuf(format=tarfile.GNU_FORMAT) + (data + b"\0" * padding if info.size else b"")


def tar_bytes(members) -> bytes:
    """A tar like `tar -C <folder> -cf - .` writes: ./, the members, two zero blocks, padding."""
    body = raw_member("./", kind=tarfile.DIRTYPE)
    for name, kind, data in members:
        body += raw_member(name, data, {"dir": tarfile.DIRTYPE, "file": tarfile.REGTYPE}[kind])
    body += b"\0" * 1024
    return body + b"\0" * ((-len(body)) % 10240)


MEDIA_TAR = tar_bytes([("./documents", "dir", b""), (f"./documents/{PERSONAL_FILE_NAME}", "file", b"%PDF-1.4 x")])
LOGS_TAR = tar_bytes([("./audit.log", "file", b'{"event": "role_changed"}\n'), ("./waitress.log", "file", b"")])
# The security review's set: a member, a damaged header, then a link and an absolute path. Python's
# reader stops at the damaged header; GNU tar skips it and extracts what follows.
HOSTILE_TAR = (raw_member("./ok.txt", b"ok") + b"X" * 512
               + raw_member("./environ", kind=tarfile.SYMTYPE, linkname="/proc/self/environ")
               + raw_member("/etc/evil", b"evil") + b"\0" * 1024)
LINK_TAR = tar_bytes([]).rstrip(b"\0") + raw_member("./link", kind=tarfile.SYMTYPE, linkname="/etc/passwd") + b"\0" * 1024
ESCAPING_TAR = raw_member("../escape.txt", b"x") + b"\0" * 1024
TRUNCATED_TAR = raw_member("./big.bin", b"y" * 4096)[:1024]
DUMP = b"PGDMP fake custom-format archive"


def listing(tables=("users", "documents", "device_tokens", "django_session"), data=("users", "documents")) -> bytes:
    """What `pg_restore --list` prints: a TABLE entry for each table, a TABLE DATA entry for each with data."""
    lines = [b"; Archive created"]
    for number, table in enumerate(tables):
        lines.append(f"{230 + number}; 1259 {16400 + number} TABLE public {table} callready_server".encode())
    lines.append(b"240; 1259 16500 SEQUENCE public users_id_seq callready_server")
    for number, table in enumerate(data):
        lines.append(f"{3001 + number}; 0 {16400 + number} TABLE DATA public {table} callready_server".encode())
    return b"\n".join(lines) + b"\n"


RESTORE_LIST = listing()
POSTGRES_DB = b"callready_hosted"


class FakeError(BaseException):
    """Raised by the fake for a command it does not know. Not an Exception, so ops.main's catch-all
    cannot turn a broken test into a quiet FAILED."""


def pax_member_with_infinite_mtime() -> bytes:
    info = tarfile.TarInfo("./x.txt")
    info.size = 1
    info.pax_headers = {"mtime": "inf"}
    return info.tobuf(format=tarfile.PAX_FORMAT) + b"x" + b"\0" * 511


INFINITE_MTIME_TAR = pax_member_with_infinite_mtime() + b"\0" * 1024


# --- Fingerprints and the config output -------------------------------------------------------------------


def fingerprint(**changes) -> dict:
    data = {
        "format": 1,
        "database": "callready_hosted",
        "ai_provider": "anthropic",
        "embedding_model": "voyage-4",
        "embedding_dimension": 1024,
        "chat_model": "claude-haiku-5-5",
        "vector_columns": {"content_chunks": 1024, "knowledge_gaps": 1024},
        "row_models": {"content_chunks": {"voyage-4": 5}, "knowledge_gaps": {}},
        "migrations_applied": ["accounts.0001_initial", "applications.0005_seed_delete_own_documents"],
        "migrations_available": ["accounts.0001_initial", "applications.0005_seed_delete_own_documents"],
        "table_rows": {"users": 2, "documents": 6, "device_tokens": 1, "django_session": 3},
        "media_files": {"referenced": 6, "missing": 0},
        "postgres_version": 160013,
        "pgvector_version": "0.8.7",
    }
    data.update(changes)
    return data


def empty_target(**changes) -> dict:
    """A target before its restore: the database holds no table yet."""
    empty = {"vector_columns": {}, "row_models": {}, "migrations_applied": [], "table_rows": {},
             "media_files": {"referenced": 0, "missing": 0}}
    return fingerprint(**{**empty, **changes})


def restored(**changes) -> dict:
    """The target after the database is loaded: the signed-out tables are empty."""
    return fingerprint(table_rows={"users": 2, "documents": 6, "device_tokens": 0, "django_session": 0}, **changes)


PROXY_ENVIRONMENT = {"CALLREADY_HTTP_PORT": "8080", "CALLREADY_SITE_ADDRESS": "callready.localhost:8443",
                     "CALLREADY_CADDY_LOCAL_CERTS": "local_certs", "CALLREADY_CADDY_DEFAULT_SNI": ""}


def config_json(ports_by_service=None, proxy_environment=None) -> bytes:
    ports_by_service = ports_by_service or {
        "proxy": [mapping("127.0.0.1", 8443, 8443), mapping("127.0.0.1", 8080, 8080)],
    }
    services = {
        "db": {"environment": {"POSTGRES_PASSWORD": SECRET_IN_CONFIG}},
        "server": {"environment": {"DATABASE_URL": f"postgres://u:{SECRET_IN_CONFIG}@db/x",
                                   "SECRET_KEY": SECRET_IN_CONFIG}},
        "proxy": {"environment": {**PROXY_ENVIRONMENT, **(proxy_environment or {})}},
    }
    for name, published in ports_by_service.items():
        services.setdefault(name, {})["ports"] = published
    return json.dumps({"name": "callready-hosted", "services": services}).encode()


def mapping(host, published, target):
    return {"mode": "ingress", "host_ip": host, "target": target, "published": str(published), "protocol": "tcp"}


# --- The fake Docker --------------------------------------------------------------------------------------


@dataclass
class Call:
    argv: list
    args: list
    stdin: Path | None
    stdout: Path | None
    timeout: int
    stdin_bytes: bytes | None


@dataclass
class FakeDocker:
    """Answers `docker compose ...` as the stack would. ``args`` is what follows the -f files."""

    running: set = field(default_factory=lambda: {"db", "server", "proxy"})
    paused: set = field(default_factory=set)
    states: dict = field(default_factory=dict)  # other statuses: {"restarting": {"server"}}
    source: dict = field(default_factory=fingerprint)
    targets: list = field(default_factory=list)  # what `run ... deployment_fingerprint` gives, in turn, once set
    media_tar: bytes = MEDIA_TAR
    logs_tar: bytes = LOGS_TAR
    target_media_listing: bytes = b""
    target_restored_logs: bytes = b""
    fail: set = field(default_factory=set)  # names of steps that exit 1
    config: bytes = field(default_factory=config_json)
    postgres_db: bytes = POSTGRES_DB  # what the database container names its database
    restore_list: bytes = RESTORE_LIST
    calls: list = field(default_factory=list)

    def run(self, argv, *, stdin=None, stdout=None, timeout=ops.SHORT):
        files_end = max(index for index, value in enumerate(argv) if value == "-f") + 2
        args = argv[files_end:]
        step, output = self.answer(args)
        self.calls.append(Call(list(argv), list(args), stdin, stdout, timeout,
                               stdin.read_bytes() if stdin else None))
        self.calls[-1].step = step
        if step in self.fail:
            return ops.Result(1, b"", f"{step} failed for {PERSONAL_FILE_NAME}".encode())
        if stdout is not None:
            stdout.write_bytes(output)
            output = b""
        return ops.Result(0, output, b"")

    def status(self, name):
        if name == "running":
            return self.running
        if name == "paused":
            return self.paused
        return self.states.get(name, set())

    def answer(self, args):
        joined = " ".join(args)
        if args[:2] == ["ps", "--status"]:
            return "ps", "\n".join(sorted(self.status(args[2]))).encode()
        if args[0] == "pause":
            self.running.discard("server")
            self.paused.add("server")
            return "pause", b""
        if args[0] == "unpause":
            if "unpause" not in self.fail:
                self.paused.discard("server")
                self.running.add("server")
            return "unpause", b""
        if args[0] == "up":
            return "up", b""
        if args[0] == "config":
            return "config", self.config
        if "deployment_fingerprint" in args:
            if self.targets:
                return "target_fingerprint", (json.dumps(self.targets.pop(0)) + "\n").encode()
            return "fingerprint", (json.dumps(self.source) + "\n").encode()
        if "pg_dump --version" in joined:
            return "pg_dump_version", b"pg_dump (PostgreSQL) 16.13\n"
        if ops.PG_DUMP in args:
            return "dump", DUMP
        if ops.PG_RESTORE_LIST in args:
            return "list", self.restore_list
        if ops.POSTGRES_DB_NAME in args:
            return "postgres_db", self.postgres_db
        if ops.PG_RESTORE_PARSE in args:
            return "parse", b""
        if ops.PG_RESTORE in args:
            return "restore", b""
        if "tar" in args and "-cf" in args:
            return ("media_tar", self.media_tar) if ops.MEDIA_DIR in args else ("logs_tar", self.logs_tar)
        if "tar" in args and "-xf" in args:
            return "media_extract", b""
        if ops.LOGS_EXTRACT in args:
            return "logs_extract", b""
        if "find" in args:
            return ("find_media", self.target_media_listing) if ops.MEDIA_DIR in args else \
                ("find_logs", self.target_restored_logs)
        if "after_restore" in args:
            return "after_restore", b"database: callready_hosted\ndevice tokens deleted: 0\nsessions deleted: 0\n"
        if "migrate" in args:
            return "migrate", b"No migrations to apply.\n"
        if "check" in args:
            return "check", b"System check identified no issues (0 silenced).\n"
        if args[:5] == ["exec", "-T", "server", "python", "manage.py"]:
            return "scheduled", b"database: callready_hosted\nqueue: empty\n"
        raise FakeError(f"unexpected docker command: {args}")

    def steps(self, *, without_ps=True):
        return [call.step for call in self.calls if not (without_ps and call.step == "ps")]

    def call(self, step):
        return next(call for call in self.calls if call.step == step)


WRITES = {"restore", "after_restore", "check", "media_extract", "logs_extract", "migrate"}
VALID_ENV = (
    "CALLREADY_HTTPS_BIND_ADDRESS=127.0.0.1\nCALLREADY_HTTPS_PORT=8443\nCALLREADY_HTTP_BIND_ADDRESS=127.0.0.1\n"
    "CALLREADY_HTTP_PORT=8080\nCALLREADY_SITE_ADDRESS=callready.localhost:8443\nCALLREADY_CADDY_LOCAL_CERTS=local_certs\n"
    "CALLREADY_LAN_ADDRESS=\nCALLREADY_CADDY_DEFAULT_SNI=\nCALLREADY_DB_NAME=callready_hosted\n"
    f"CALLREADY_DB_USER=callready_server\nCALLREADY_DB_PASSWORD={SECRET_IN_ENV}\n# A comment, with a $ in it\n"
    f"SECRET_KEY={SECRET_IN_ENV}\nALLOWED_HOSTS=callready.localhost\nCSRF_TRUSTED_ORIGINS=\nSESSION_COOKIE_SECURE=True\n"
    "CSRF_COOKIE_SECURE=True\nSECURE_HSTS_SECONDS=0\nPUBLIC_BASE_URL=https://callready.localhost:8443\n"
    "AI_PROVIDER=anthropic\nANTHROPIC_API_KEY=\nVOYAGE_API_KEY=\nTRANSCRIPTION_PROVIDER=none\n"
)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """A temporary deploy/.env written like the real one, the real example, and a temporary pause
    marker. The real deploy/.env is never read."""
    env_file = tmp_path / "deploy.env"
    env_file.write_text(VALID_ENV, encoding="utf-8")
    monkeypatch.setattr(ops, "ENV_FILE", env_file)
    monkeypatch.setattr(ops, "PAUSE_MARKER", tmp_path / "state" / "ops-pause.json")
    return env_file


@pytest.fixture
def outside(tmp_path):
    """A folder outside any git checkout, where a backup may go."""
    folder = tmp_path / "sets"
    if ops.inside_checkout(tmp_path) is not None:
        pytest.skip("the temporary folder is inside a git checkout")
    return folder


def main(argv, docker=None, environ=None):
    return ops.main(argv, runner=docker or FakeDocker(), environ=environ or {})


def backup(docker, destination, keep=14, now=CLOCK, environ=None):
    return ops.backup(ops.Compose(docker), destination, keep=keep, log=ops.Log(), environ=environ or {},
                      now=lambda: now, commit=lambda: "0" * 40)


def make_set(destination, docker=None, moment=CLOCK):
    destination.mkdir(parents=True, exist_ok=True)
    ops.backup(ops.Compose(docker or FakeDocker()), destination, keep=99, log=ops.Log(), environ={},
               now=lambda: moment, commit=lambda: None)
    return destination / ops.set_name(moment)


def rewrite_manifest(folder, change):
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    change(manifest)
    path.write_text(json.dumps(manifest), encoding="utf-8")


# --- Every Docker call names the stack, and nothing destructive exists -------------------------------


def test_every_call_names_the_project_the_folder_and_the_file():
    argv = ops.Compose(FakeDocker()).argv("ps", "--status", "running", "--services")

    assert argv[:7] == ["compose", "-p", "callready-hosted", "--project-directory", str(DEPLOY), "-f",
                        str(DEPLOY / "compose.yml")]
    assert ops.Compose(FakeDocker(), lan=True).argv("config", "--quiet")[7:9] == ["-f", str(DEPLOY / "compose.lan.yml")]


@pytest.mark.parametrize("command", ["down", "rm", "stop", "restart", "kill", "volume", "start", "build",
                                     "cp", "create", "prune", "system", "images", ""])
def test_no_other_compose_subcommand_is_ever_run(command):
    docker = FakeDocker()
    with pytest.raises(ops.Refused):
        ops.Compose(docker)(*([command] if command else []))
    assert docker.calls == []


def test_the_seven_subcommands_read_run_pause_unpause_and_start_only():
    assert ops.ALLOWED_COMPOSE_COMMANDS == {"config", "ps", "exec", "run", "pause", "unpause", "up"}


@pytest.mark.parametrize("args", [
    ("exec", "server", "-T", "true"),
    ("exec", "-T"),
    ("run", "-T", "--rm", "--no-deps", "server", "true"),
    ("run", "--rm", "-T", "server", "true"),
    ("run", "--rm", "--no-deps", "server", "-T", "true"),
    ("pause", "db"),
    ("unpause",),
    ("up",),
    ("up", "-d", "--force-recreate"),
    ("up", "-d", "web"),
    ("up", "--build", "-d"),
], ids=lambda args: " ".join(args))
def test_each_subcommand_has_one_form(args):
    """-T in its place for exec and run, with --rm and --no-deps for run; pause and unpause name the
    server; up is `up -d` and service names only."""
    with pytest.raises(ValueError):
        ops.Compose(FakeDocker()).argv(*args)


def test_the_forms_that_are_allowed():
    compose = ops.Compose(FakeDocker())
    for args in (("exec", "-T", "server", "true"), ("run", "--rm", "--no-deps", "-T", "server", "true"),
                 ("pause", "server"), ("unpause", "server"), ("up", "-d"), ("up", "-d", "db", "proxy")):
        assert compose.argv(*args)[7:] == list(args)


def test_up_is_run_from_one_place_the_up_function():
    """`up` joined the allowed subcommands for `ops.py up` alone (the security review's S-M1)."""
    tree = ast.parse((DEPLOY / "ops.py").read_text(encoding="utf-8"))
    callers = []
    for function in (node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)):
        for call in (node for node in ast.walk(function) if isinstance(node, ast.Call)):
            calls_compose = isinstance(call.func, ast.Name) and call.func.id in ("compose", "one_off", "step")
            if calls_compose and call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == "up":
                callers.append(function.name)
    assert callers == ["up"]


def test_the_script_uses_the_standard_library_alone_and_runs_no_shell():
    tree = ast.parse((DEPLOY / "ops.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported - set(sys.stdlib_module_names)
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "shell":
            raise AssertionError("no subprocess call runs a shell")


# --- make-env --------------------------------------------------------------------------------------


def test_make_env_fills_the_two_secrets_and_changes_nothing_else(tmp_path, capsys):
    target = tmp_path / ".env"
    example = (DEPLOY / ".env.example").read_text(encoding="utf-8")

    assert ops.make_env(DEPLOY / ".env.example", target, log=ops.Log()) == ops.DONE

    written = target.read_text(encoding="utf-8").splitlines()
    original = example.splitlines()
    assert len(written) == len(original)
    changed = {index for index, (old, new) in enumerate(zip(original, written)) if old != new}
    assert {original[index] for index in changed} == {"CALLREADY_DB_PASSWORD=", "SECRET_KEY="}
    values = dict(line.split("=", 1) for line in (written[index] for index in changed))
    assert len(values["CALLREADY_DB_PASSWORD"]) == 64 and int(values["CALLREADY_DB_PASSWORD"], 16) >= 0
    assert len(values["SECRET_KEY"]) >= 50 and len(set(values["SECRET_KEY"])) >= 5
    out = capsys.readouterr().out
    assert "CALLREADY_DB_PASSWORD and SECRET_KEY" in out
    for value in values.values():
        assert not ops.UNSAFE_IN_VALUE.search(value)
        assert value not in out


def test_make_env_never_overwrites_an_existing_file(tmp_path):
    target = tmp_path / ".env"
    target.write_text("KEEP=me\n", encoding="utf-8")

    with pytest.raises(ops.Refused):
        ops.make_env(DEPLOY / ".env.example", target, log=ops.Log())
    assert target.read_text(encoding="utf-8") == "KEEP=me\n"


def test_make_env_refuses_an_example_without_exactly_one_empty_line_for_each_secret(tmp_path):
    example = tmp_path / "example"
    example.write_text("SECRET_KEY=\nSECRET_KEY=\nCALLREADY_DB_PASSWORD=\n", encoding="utf-8")

    with pytest.raises(ops.Refused):
        ops.make_env(example, tmp_path / ".env", log=ops.Log())
    assert not (tmp_path / ".env").exists()


def test_make_env_writes_lf_whatever_the_examples_line_endings(tmp_path):
    """A working copy of the example may be CRLF on Windows; git stores LF, and so does deploy/.env
    (the audit of S3-4a, round 2)."""
    example = tmp_path / "example"
    example.write_bytes(b"A=1\r\nCALLREADY_DB_PASSWORD=\r\nSECRET_KEY=\r\n")

    ops.make_env(example, tmp_path / ".env", log=ops.Log())

    data = (tmp_path / ".env").read_bytes()
    assert b"\r" not in data and data.count(b"\n") == 3
    assert data.startswith(b"A=1\nCALLREADY_DB_PASSWORD=")


def test_a_file_written_by_make_env_passes_the_pre_start_check(tmp_path, monkeypatch, capsys):
    target = tmp_path / ".env"
    ops.make_env(DEPLOY / ".env.example", target, log=ops.Log())
    monkeypatch.setattr(ops, "ENV_FILE", target)

    assert main(["ports"]) == ops.DONE
    assert "Warning" not in capsys.readouterr().out


# --- The pre-start check: ports (C-21's S3-4a item 9; the security review's C-5 and C-6) ---------------


def test_ports_prints_the_two_loopback_lines_and_no_secret(capsys):
    docker = FakeDocker()

    assert main(["ports"], docker) == ops.DONE

    out = capsys.readouterr().out
    assert "proxy: 127.0.0.1:8443 -> 8443/tcp" in out
    assert "proxy: 127.0.0.1:8080 -> 8080/tcp" in out
    assert SECRET_IN_CONFIG not in out and SECRET_IN_ENV not in out
    assert docker.calls[0].args == ["config", "--format", "json"]


@pytest.mark.parametrize("name", ["CALLREADY_HTTPS_BIND_ADDRESS", "COMPOSE_PROJECT_NAME", "callready_db_name"])
def test_ports_refuses_a_session_variable_that_outranks_the_env_file(name, capsys):
    docker = FakeDocker()

    assert main(["ports"], docker, environ={name: "0.0.0.0-value"}) == ops.REFUSED

    out = capsys.readouterr().out
    assert name in out and "0.0.0.0-value" not in out
    assert docker.calls == []


@pytest.mark.parametrize(("line", "phrase"), [
    ("REGISTRATION_OPEN", "bare name"),
    ("SOME_SETTING", "bare name"),
    ("export DEBUG=True", "starts with 'export'"),
    (f"SECRET_KEY=$OTHER{SECRET_IN_ENV}", "$ outside single quotes"),
    (f'SECRET_KEY="${{OTHER}}{SECRET_IN_ENV}"', "$ outside single quotes"),
    (f"SECRET_KEY='{SECRET_IN_ENV}'#$X", "$ outside single quotes"),
    (f"secret key={SECRET_IN_ENV}", "not a plain variable name"),
    ("REGISTRATION_OPEN=True", "registration stays closed"),
], ids=["bare-switch", "bare-name", "export", "dollar", "dollar-in-double-quotes", "dollar-after-quote",
        "bad-name", "registration-switch"])
def test_an_env_line_that_could_carry_a_session_value_is_refused_before_docker_is_reached(isolated, line, phrase, capsys):
    isolated.write_text(VALID_ENV + line + "\n", encoding="utf-8")
    docker = FakeDocker()

    assert main(["ports"], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert phrase in out and SECRET_IN_ENV not in out and "$OTHER" not in out
    assert docker.calls == []


def test_a_single_quoted_dollar_and_a_commented_dollar_are_accepted(isolated):
    isolated.write_text(VALID_ENV.replace(f"SECRET_KEY={SECRET_IN_ENV}", f"SECRET_KEY='{SECRET_IN_ENV}$'"),
                        encoding="utf-8")

    assert main(["ports"]) == ops.DONE


def test_names_the_example_does_not_hold_are_warned_of_by_name_alone(isolated, capsys):
    isolated.write_text(VALID_ENV + f"EXTRA_SETTING={SECRET_IN_ENV}\n", encoding="utf-8")

    assert main(["ports"]) == ops.DONE

    out = capsys.readouterr().out
    assert "Warning: deploy/.env sets names deploy/.env.example does not hold: EXTRA_SETTING." in out
    assert SECRET_IN_ENV not in out


def test_a_missing_env_file_is_refused(isolated):
    isolated.unlink()
    assert main(["ports"]) == ops.REFUSED


@pytest.mark.parametrize(("variable", "value"), [
    ("CALLREADY_CADDY_LOCAL_CERTS", "local_certs\n\tadmin 0.0.0.0:2019"),
    ("CALLREADY_CADDY_LOCAL_CERTS", "on_demand"),
    ("CALLREADY_CADDY_DEFAULT_SNI", "default_sni 192.0.2.10\n}\n:2019 {"),
    ("CALLREADY_CADDY_DEFAULT_SNI", "default_sni example.com"),
    ("CALLREADY_CADDY_DEFAULT_SNI", "default_sni 192.0.2.300"),
    ("CALLREADY_CADDY_DEFAULT_SNI", "default_sni  192.0.2.10"),
    ("CALLREADY_SITE_ADDRESS", "https://callready.localhost:8443"),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:8443 {"),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:8443\nadmin.example.com"),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:8443 localhost:8443"),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:8443,localhost:8443"),
    ("CALLREADY_SITE_ADDRESS", ""),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:８４４３"),
])
def test_a_caddy_value_outside_its_one_safe_form_is_refused_by_name(variable, value, capsys):
    docker = FakeDocker(config=config_json(proxy_environment={variable: value}))

    assert main(["ports"], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert variable in out
    if value.strip():
        assert value.strip() not in out


@pytest.mark.parametrize(("variable", "value"), [
    ("CALLREADY_CADDY_LOCAL_CERTS", ""),
    ("CALLREADY_CADDY_DEFAULT_SNI", "default_sni 192.0.2.10"),
    ("CALLREADY_SITE_ADDRESS", "callready.localhost:8443, localhost:8443, 192.0.2.10:8443"),
    ("CALLREADY_SITE_ADDRESS", "callready.example.com"),
])
def test_the_safe_caddy_values_pass(variable, value):
    assert main(["ports"], FakeDocker(config=config_json(proxy_environment={variable: value}))) == ops.DONE


@pytest.mark.parametrize("ports_by_service", [
    {"proxy": [mapping("", 8443, 8443), mapping("127.0.0.1", 8080, 8080)]},
    {"proxy": [mapping("0.0.0.0", 8443, 8443), mapping("127.0.0.1", 8080, 8080)]},
    {"proxy": [mapping("127.0.0.1", 8443, 8443), mapping("192.0.2.10", 8080, 8080)]},
    {"proxy": [mapping("127.0.0.1", 8443, 8443), mapping("127.0.0.1", 8080, 8080)],
     "server": [mapping("127.0.0.1", 8000, 8000)]},
    {"proxy": [mapping("127.0.0.1", 8443, 8443), mapping("127.0.0.1", 8080, 8080),
               mapping("192.0.2.10", 8443, 8443)]},
], ids=["every-interface", "0.0.0.0", "http-beyond-loopback", "server-publishes", "lan-without-the-flag"])
def test_ports_refuses_anything_but_the_proxys_two_loopback_ports(ports_by_service):
    assert main(["ports"], FakeDocker(config=config_json(ports_by_service))) == ops.REFUSED


LAN = {"proxy": [mapping("127.0.0.1", 8443, 8443), mapping("127.0.0.1", 8080, 8080), mapping("192.0.2.10", 8443, 8443)]}


def test_ports_with_the_lan_file_accepts_https_on_the_lan_address_beside_loopback(capsys):
    docker = FakeDocker(config=config_json(LAN))

    assert main(["ports", "--lan"], docker) == ops.DONE

    assert "proxy: 192.0.2.10:8443 -> 8443/tcp" in capsys.readouterr().out
    assert str(DEPLOY / "compose.lan.yml") in docker.calls[0].argv


def test_ports_with_the_lan_file_refuses_the_plain_http_port_on_the_lan_address():
    lan = {"proxy": [mapping("127.0.0.1", 8443, 8443), mapping("127.0.0.1", 8080, 8080),
                     mapping("192.0.2.10", 8080, 8080)]}

    assert main(["ports", "--lan"], FakeDocker(config=config_json(lan))) == ops.REFUSED


# --- up (the security review's S-M1) -----------------------------------------------------------------------


def test_up_checks_then_starts_in_that_order():
    docker = FakeDocker()

    assert main(["up"], docker) == ops.DONE

    assert docker.steps() == ["config", "up"]
    assert docker.call("up").args == ["up", "-d"]


def test_up_names_the_services_it_is_given_and_the_lan_file():
    docker = FakeDocker(config=config_json(LAN))

    assert main(["up", "--lan", "db"], docker) == ops.DONE

    assert docker.call("up").args == ["up", "-d", "db"]
    assert str(DEPLOY / "compose.lan.yml") in docker.call("up").argv


@pytest.mark.parametrize("problem", ["session", "port", "env-line", "caddy"])
def test_up_starts_nothing_when_a_check_refuses(problem, isolated):
    docker = FakeDocker()
    environ = {}
    if problem == "session":
        environ = {"COMPOSE_FILE": "x"}
    elif problem == "port":
        docker = FakeDocker(config=config_json({"proxy": [mapping("0.0.0.0", 8443, 8443), mapping("127.0.0.1", 8080, 8080)]}))
    elif problem == "env-line":
        isolated.write_text(VALID_ENV + "export X=1\n", encoding="utf-8")
    else:
        docker = FakeDocker(config=config_json(proxy_environment={"CALLREADY_CADDY_LOCAL_CERTS": "x"}))

    assert main(["up"], docker, environ=environ) == ops.REFUSED
    assert "up" not in docker.steps()


def test_up_unpauses_a_server_a_stopped_backup_left_paused_before_it_starts(capsys):
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["up"], docker) == ops.DONE

    assert docker.steps() == ["config", "unpause", "up"]
    assert "no backup is running: ops.py up unpauses it" in capsys.readouterr().out


def test_up_refuses_while_a_backup_holds_the_pause():
    ops.write_pause_marker(datetime.datetime.now(datetime.timezone.utc))
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["up"], docker) == ops.REFUSED
    assert "up" not in docker.steps() and "unpause" not in docker.steps()


# --- unpause (the security review's C-8) ------------------------------------------------------------------


def test_unpause_does_nothing_when_the_server_is_not_paused():
    docker = FakeDocker()
    assert main(["unpause"], docker) == ops.DONE
    assert "unpause" not in docker.steps()


def test_unpause_refuses_while_a_fresh_marker_says_a_backup_is_running(capsys):
    ops.write_pause_marker(datetime.datetime.now(datetime.timezone.utc))
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["unpause"], docker) == ops.REFUSED
    assert "unpause" not in docker.steps()
    assert str(ops.PAUSE_MARKER) in capsys.readouterr().out


def test_unpause_unpauses_once_the_marker_is_stale():
    ops.write_pause_marker(datetime.datetime.now(datetime.timezone.utc) - ops.PAUSE_MARKER_STALE_AFTER
                           - datetime.timedelta(minutes=1))
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["unpause"], docker) == ops.DONE
    assert docker.steps() == ["unpause"] and not ops.PAUSE_MARKER.exists()


# --- backup ------------------------------------------------------------------------------------------


def test_a_backup_takes_its_fingerprint_and_copies_inside_the_pause(outside):
    docker = FakeDocker()

    assert backup(docker, outside) == ops.DONE

    assert docker.steps() == ["pg_dump_version", "postgres_db", "pause", "fingerprint", "dump", "media_tar",
                              "logs_tar", "unpause", "list", "parse"]
    steps = docker.steps()
    assert steps.index("pause") < steps.index("fingerprint") < steps.index("unpause")
    # --skip-checks: no provider call while the server is paused (the reviews of S3-4a, round 2).
    assert docker.call("fingerprint").args == ["run", "--rm", "--no-deps", "-T", "server", "python", "manage.py",
                                               "deployment_fingerprint", "--skip-checks"]


def test_the_set_holds_three_files_and_a_manifest_that_names_them(outside):
    backup(FakeDocker(), outside)

    folder = outside / "20261207T163000Z"
    assert sorted(path.name for path in folder.iterdir()) == ["database.dump", "logs.tar", "manifest.json", "media.tar"]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["format"] == 3 and manifest["name"] == folder.name
    assert manifest["postgres_db"] == "callready_hosted" and manifest["dump_tables"] == 4
    assert set(manifest["files"]) == {"database.dump", "media.tar", "logs.tar"}
    assert manifest["fingerprint"] == fingerprint()
    assert manifest["excluded_table_data"] == ["device_tokens", "django_session"]
    assert manifest["table_data_entries"] == 2 and manifest["commit"] == "0" * 40
    for name in ("database.dump", "media.tar", "logs.tar"):
        assert manifest["files"][name]["sha256"] == ops.sha256(folder / name)
    assert manifest["tars"]["media.tar"]["files"] == 1 and manifest["tars"]["logs.tar"]["files"] == 2
    assert not list(outside.glob("*.partial")) and not (outside / ops.LOCK_NAME).exists()


def test_the_dump_leaves_out_the_credential_tables_rows_and_runs_as_the_containers_own_user(outside):
    docker = FakeDocker()
    backup(docker, outside)

    assert docker.call("dump").args[:4] == ["exec", "-T", "db", "sh"]
    for part in ('"$POSTGRES_USER"', "--format=custom", "--no-owner", "--no-privileges",
                 "--exclude-table-data=public.django_session", "--exclude-table-data=public.device_tokens"):
        assert part in ops.PG_DUMP, part


def test_pause_and_unpause_name_the_server_and_every_one_off_run_is_rm_no_deps_no_tty(outside):
    docker = FakeDocker()
    backup(docker, outside)

    assert docker.call("pause").args == ["pause", "server"]
    assert docker.call("unpause").args == ["unpause", "server"]
    assert docker.call("media_tar").args == ["run", "--rm", "--no-deps", "-T", "server", "tar", "-C",
                                             "/srv/callready/media", "-cf", "-", "."]
    assert docker.call("logs_tar").args == ["run", "--rm", "--no-deps", "-T", "server", "tar", "-C",
                                            "/srv/callready/logs", "-cf", "-", "."]
    for call in docker.calls:
        if call.args[0] == "run":
            assert call.args[1:4] == ["--rm", "--no-deps", "-T"]
        if call.args[0] == "exec":
            assert call.args[1] == "-T"


def test_every_step_inside_the_pause_has_a_time_limit_inside_the_backup_tasks(outside):
    docker = FakeDocker()
    backup(docker, outside)

    steps = docker.steps()
    inside = [call for call in docker.calls[steps.index("pause") + 2: ] if call.step in
              ("fingerprint", "dump", "media_tar", "logs_tar")]
    assert [call.timeout for call in inside] == [ops.FINGERPRINT_TIMEOUT, ops.DUMP_TIMEOUT, ops.MEDIA_TAR_TIMEOUT,
                                                 ops.LOGS_TAR_TIMEOUT]
    assert sum(call.timeout for call in inside) == ops.PAUSE_BUDGET < 120 * 60 - ops.SHORT


def test_the_pause_marker_exists_for_the_pause_alone(outside):
    seen = []

    class Watching(FakeDocker):
        def answer(self, args):
            if args[0] in ("pause", "unpause"):
                seen.append((args[0], ops.PAUSE_MARKER.exists()))
            return super().answer(args)

    backup(Watching(), outside)

    assert seen == [("pause", True), ("unpause", True)]
    assert not ops.PAUSE_MARKER.exists()


def test_the_backup_leaves_out_the_outbox_the_proxy_volumes_and_the_env_file(outside):
    docker = FakeDocker()
    backup(docker, outside)

    copied = " ".join(" ".join(call.args) for call in docker.calls)
    assert ops.MEDIA_DIR in copied and ops.LOGS_DIR in copied
    for left_out in ("/srv/callready/outbox", "/data", "/config", ".env"):
        assert left_out not in copied


def test_a_failed_dump_still_unpauses_the_server_clears_the_marker_and_leaves_no_complete_set(outside):
    docker = FakeDocker(fail={"dump"})

    assert main(["backup", "--destination", str(outside)], docker) == ops.FAILED

    assert docker.steps().index("unpause") > docker.steps().index("pause")
    assert "server" in docker.running and not docker.paused
    assert not ops.PAUSE_MARKER.exists()
    assert ops.complete_sets(outside) == []


def test_a_tar_failure_does_not_show_tars_error_text(outside, capsys):
    assert main(["backup", "--destination", str(outside)], FakeDocker(fail={"media_tar"})) == ops.FAILED

    out = capsys.readouterr().out
    assert "its error text is not shown, because it names files" in out
    assert PERSONAL_FILE_NAME not in out


def test_a_server_that_cannot_be_unpaused_is_reported_and_the_backup_fails(outside, capsys):
    docker = FakeDocker(fail={"unpause"})

    assert main(["backup", "--destination", str(outside)], docker) == ops.FAILED

    out = capsys.readouterr().out
    assert "STILL PAUSED" in out and "ops.py unpause" in out
    assert not ops.PAUSE_MARKER.exists()


def test_a_failed_full_parse_of_the_dump_fails_the_backup(outside):
    assert main(["backup", "--destination", str(outside)], FakeDocker(fail={"parse"})) == ops.FAILED
    assert ops.complete_sets(outside) == []


def test_the_next_backup_removes_a_set_a_stopped_run_left_incomplete(outside):
    outside.mkdir()
    (outside / "20261201T010000Z.partial").mkdir()
    (outside / "not-a-set.partial").mkdir()

    backup(FakeDocker(), outside)

    assert not (outside / "20261201T010000Z.partial").exists()
    assert (outside / "not-a-set.partial").exists()


def test_a_backup_into_a_git_checkout_is_refused_before_docker_is_reached(tmp_path):
    (tmp_path / ".git").mkdir()
    docker = FakeDocker()

    assert main(["backup", "--destination", str(tmp_path / "backups")], docker) == ops.REFUSED
    assert docker.calls == [] and not (tmp_path / "backups").exists()


@pytest.mark.parametrize("variable", ["OneDrive", "OneDriveConsumer", "OneDriveCommercial"])
def test_a_backup_under_onedrive_is_refused_before_docker_is_reached(outside, tmp_path, variable):
    docker = FakeDocker()

    assert main(["backup", "--destination", str(outside / "inner")], docker,
                environ={variable: str(outside)}) == ops.REFUSED
    assert docker.calls == [] and not outside.exists()


def test_a_onedrive_folder_elsewhere_does_not_refuse(outside, tmp_path):
    assert main(["backup", "--destination", str(outside)], FakeDocker(),
                environ={"OneDrive": str(tmp_path / "OneDrive")}) == ops.DONE


def test_a_relative_destination_is_refused():
    docker = FakeDocker()
    assert main(["backup", "--destination", "backups"], docker) == ops.REFUSED
    assert docker.calls == []


@pytest.mark.parametrize("stopped", ["server", "db"])
def test_a_backup_of_a_stack_that_is_not_running_is_refused_and_pauses_nothing(outside, stopped):
    docker = FakeDocker(running={"db", "server", "proxy"} - {stopped})

    assert main(["backup", "--destination", str(outside)], docker) == ops.REFUSED
    assert "pause" not in docker.steps()


def test_a_server_left_paused_with_no_backup_running_is_unpaused_first(outside):
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert backup(docker, outside) == ops.DONE
    assert docker.steps()[0] == "unpause"


def test_a_server_held_paused_by_another_backup_is_refused(outside):
    ops.write_pause_marker(CLOCK)
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    with pytest.raises(ops.Refused, match="Another backup holds the server paused"):
        backup(docker, outside)
    assert "unpause" not in docker.steps() and "pause" not in docker.steps()


def complete(folder: Path):
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}", encoding="utf-8")


def test_the_fourteen_newest_complete_sets_are_kept(outside):
    for day in range(1, 16):
        complete(outside / f"202611{day:02d}T033000Z")
    (outside / "20261101T000000Z-copy").mkdir()
    (outside / "20261102T000000Z").mkdir()  # no manifest: not a complete set, never deleted

    backup(FakeDocker(), outside)

    kept = [path.name for path in ops.complete_sets(outside)]
    assert len(kept) == 14 and kept[-1] == "20261207T163000Z" and kept[0] == "20261103T033000Z"
    assert (outside / "20261101T000000Z-copy").exists() and (outside / "20261102T000000Z").exists()


def test_keep_one_never_deletes_the_set_just_written_and_a_later_named_set_is_reported_and_kept(outside, capsys):
    complete(outside / "20991231T235959Z")  # named later than now
    complete(outside / "２０２６１２０８T000000Z")  # fullwidth digits: not a set name
    complete(outside / "20261201T000000Z")

    assert backup(FakeDocker(), outside, keep=1) == ops.DONE

    assert [path.name for path in ops.complete_sets(outside)] == ["20261207T163000Z", "20991231T235959Z"]
    assert (outside / "２０２６１２０８T000000Z").exists()
    assert "Warning: the set 20991231T235959Z is named later than now" in capsys.readouterr().out


def test_a_fresh_lock_refuses_a_second_backup_and_a_stale_one_is_removed(outside):
    outside.mkdir()
    lock = outside / ops.LOCK_NAME
    lock.write_text("1 now\n", encoding="utf-8")
    assert main(["backup", "--destination", str(outside)], FakeDocker()) == ops.REFUSED
    assert lock.exists()

    old = (CLOCK - datetime.timedelta(hours=7)).timestamp()
    os.utime(lock, (old, old))
    assert backup(FakeDocker(), outside) == ops.DONE
    assert not lock.exists()


@pytest.mark.parametrize("bad", [LINK_TAR, ESCAPING_TAR, HOSTILE_TAR, TRUNCATED_TAR, b"not a tar at all"],
                         ids=["link", "escaping", "damaged-header-then-link", "truncated", "garbage"])
def test_a_tar_that_is_not_only_plain_files_read_to_its_end_fails_the_backup(outside, bad):
    assert main(["backup", "--destination", str(outside)], FakeDocker(media_tar=bad)) == ops.FAILED
    assert ops.complete_sets(outside) == []


def test_neither_the_manifest_nor_the_log_names_an_uploaded_file(outside, capsys):
    log_dir = outside.parent / "logs"
    main(["backup", "--destination", str(outside), "--log-dir", str(log_dir)])

    manifest = next(outside.glob("*/manifest.json")).read_text(encoding="utf-8")
    assert PERSONAL_FILE_NAME not in manifest
    assert PERSONAL_FILE_NAME not in (log_dir / "backup.log").read_text(encoding="utf-8")
    assert PERSONAL_FILE_NAME not in capsys.readouterr().out


# --- The tar check itself (the security review's C-1) ------------------------------------------------------


def test_the_hostile_tar_is_refused_although_pythons_reader_stops_without_an_error(tmp_path):
    path = tmp_path / "hostile.tar"
    path.write_bytes(HOSTILE_TAR)
    with tarfile.open(path) as archive:
        assert [member.name for member in archive] == ["./ok.txt"]  # the reader stopped quietly

    with pytest.raises(ops.UnsafeTar, match="after the end"):
        ops.tar_check(path)


def test_the_checked_copy_holds_only_plain_files_and_folders_with_fresh_headers(tmp_path):
    source = tmp_path / "media.tar"
    source.write_bytes(MEDIA_TAR)
    copy = tmp_path / "copy.tar"

    ops.write_checked_copy(source, copy)

    with tarfile.open(copy) as archive:
        members = list(archive)
        assert [(member.name, member.type, oct(member.mode)) for member in members] == [
            ("documents", tarfile.DIRTYPE, "0o755"), (f"documents/{PERSONAL_FILE_NAME}", tarfile.REGTYPE, "0o644")]
        assert archive.extractfile(members[1]).read() == b"%PDF-1.4 x"
        assert all(member.uid == 0 and member.uname == "" for member in members)
    assert ops.tar_check(copy) == {"files": 1, "folders": 1, "file_bytes": 10}


# --- verify (the security review's S-M2) -------------------------------------------------------------------


def test_verify_accepts_a_whole_set_and_parses_the_dump_whole(outside):
    folder = make_set(outside)
    docker = FakeDocker()

    assert main(["verify", "--from", str(folder)], docker) == ops.DONE
    assert docker.steps() == ["list", "parse"]
    assert docker.call("parse").stdin == folder / "database.dump"


def test_verify_fails_when_the_dump_does_not_parse_to_its_end(outside):
    folder = make_set(outside)
    assert main(["verify", "--from", str(folder)], FakeDocker(fail={"parse"})) == ops.FAILED


def _no_files(manifest):
    manifest["files"] = {}


def _extra_file(manifest):
    manifest["files"]["extra.bin"] = manifest["files"]["database.dump"]


def _other_name(manifest):
    manifest["name"] = "20261201T000000Z"


def _fullwidth_name(manifest):
    manifest["name"] = "２０２６１２０７T163000Z"


def _format_one(manifest):
    manifest["format"] = 1


def _other_project(manifest):
    manifest["project"] = "callready"


def _tar_counts(manifest):
    manifest["tars"]["media.tar"]["files"] = 2


@pytest.mark.parametrize("change", [_no_files, _extra_file, _other_name, _fullwidth_name, _format_one,
                                    _other_project, _tar_counts],
                         ids=lambda change: change.__name__.strip("_"))
def test_verify_refuses_a_manifest_that_does_not_describe_its_own_set(outside, change):
    folder = make_set(outside)
    rewrite_manifest(folder, change)
    (folder / "database.dump").write_bytes(b"corrupted")
    docker = FakeDocker()

    assert main(["verify", "--from", str(folder)], docker) == ops.REFUSED
    assert docker.calls == []


@pytest.mark.parametrize("damage", ["changed-byte", "size", "missing-file", "missing-manifest", "not-json"])
def test_verify_refuses_a_set_whose_files_do_not_match(outside, damage):
    folder = make_set(outside)
    if damage == "changed-byte":
        data = bytearray((folder / "database.dump").read_bytes())
        data[0] ^= 1
        (folder / "database.dump").write_bytes(bytes(data))
    elif damage == "size":
        (folder / "media.tar").write_bytes(MEDIA_TAR + b"\0" * 512)
    elif damage == "missing-file":
        (folder / "logs.tar").unlink()
    elif damage == "missing-manifest":
        (folder / "manifest.json").unlink()
    else:
        (folder / "manifest.json").write_text("{not json", encoding="utf-8")

    assert main(["verify", "--from", str(folder)], FakeDocker()) == ops.REFUSED


# --- restore -------------------------------------------------------------------------------------------


def restoring(**changes):
    """A fake stack ready for a restore: the server stopped, the database running, an empty target, then
    the target as the restore loads it."""
    defaults = {"running": {"db"}, "targets": [empty_target(), restored(), restored()]}
    defaults.update(changes)
    return FakeDocker(**defaults)


def test_a_restore_checks_loads_signs_everyone_out_compares_then_writes_the_files_and_migrates(outside):
    folder = make_set(outside)
    docker = restoring()

    assert main(["restore", "--from", str(folder)], docker) == ops.DONE

    assert docker.steps() == ["list", "parse", "target_fingerprint", "postgres_db", "find_media", "find_logs",
                              "restore", "after_restore", "check", "target_fingerprint", "media_extract",
                              "logs_extract", "target_fingerprint", "migrate"]
    assert docker.call("restore").stdin == folder / "database.dump"
    assert "--single-transaction" in ops.PG_RESTORE and "--jobs" not in ops.PG_RESTORE
    assert docker.call("after_restore").args[-3:] == ["after_restore", "--confirm", "--skip-checks"]
    assert docker.call("check").args[-4:] == ["--tag", "embedding", "--fail-level", "WARNING"]


def test_the_restore_extracts_the_checked_copy_never_the_sets_own_tar(outside):
    folder = make_set(outside)
    docker = restoring()

    main(["restore", "--from", str(folder)], docker)

    for step, own in (("media_extract", "media.tar"), ("logs_extract", "logs.tar")):
        call = docker.call(step)
        assert call.stdin != folder / own and not call.stdin.exists()  # a temporary copy, removed after
        assert call.stdin_bytes != (folder / own).read_bytes()
        with tarfile.open(fileobj=io.BytesIO(call.stdin_bytes)) as archive:
            assert all(member.isfile() or member.isdir() for member in archive)
    assert docker.call("media_extract").args == ["run", "--rm", "--no-deps", "-T", "server", "tar", "-C",
                                                 "/srv/callready/media", "-xf", "-"]
    assert docker.call("logs_extract").args[-2:] == ["sh", "/srv/callready/logs/restored-20261207T163000Z"]


def test_check_only_writes_nothing(outside):
    folder = make_set(outside)
    docker = restoring()

    assert main(["restore", "--from", str(folder), "--check-only"], docker) == ops.DONE
    assert not WRITES & set(docker.steps())


@pytest.mark.parametrize(("target", "phrase"), [
    (empty_target(ai_provider="flm", embedding_model="embed-gemma", embedding_dimension=768), "AI provider"),
    (empty_target(embedding_model="voyage-4-lite"), "embedding model"),
    (empty_target(embedding_dimension=768), "vector(1024)"),
], ids=["provider", "embedding-model", "width"])
def test_a_restore_onto_another_provider_or_model_is_refused_with_d131_and_writes_nothing(outside, target, phrase, capsys):
    folder = make_set(outside)
    docker = restoring(targets=[target])

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert phrase in out and "D-131" in out and "Nothing was written" in out
    assert not WRITES & set(docker.steps())


def test_a_backup_holding_rows_of_another_model_is_refused_with_d131(outside, capsys):
    source = fingerprint(row_models={"content_chunks": {"voyage-4": 5, "embed-gemma": 2}, "knowledge_gaps": {}})
    folder = make_set(outside, FakeDocker(source=source))
    docker = restoring()

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED
    out = capsys.readouterr().out
    assert "2 content_chunks row(s) embedded by 'embed-gemma'" in out and "D-131" in out
    assert not WRITES & set(docker.steps())


@pytest.mark.parametrize(("changes", "phrase"), [
    ({"targets": [empty_target(migrations_available=["accounts.0001_initial"])]}, "lacks 1 migration"),
    ({"targets": [empty_target(postgres_version=150008)]}, "PostgreSQL is older"),
    ({"targets": [empty_target(table_rows={"users": 0})]}, "not empty"),
    ({"target_media_listing": f"/srv/callready/media/documents/{PERSONAL_FILE_NAME}\n".encode()},
     "media folder is not empty"),
    ({"target_restored_logs": b"/srv/callready/logs/restored-20261207T163000Z\n"}, "already exists"),
], ids=["migration", "postgres", "database-not-empty", "media-not-empty", "restored-logs-exist"])
def test_other_refusals_write_nothing_and_do_not_cite_d131(outside, changes, phrase, capsys):
    folder = make_set(outside)
    docker = restoring(**changes)

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert phrase in out and "Nothing was written" in out and "D-131" not in out
    assert PERSONAL_FILE_NAME not in out
    assert not WRITES & set(docker.steps())


@pytest.mark.parametrize("state", ["running", "paused", "restarting", "removing", "dead"])
def test_a_restore_needs_the_server_absent_created_or_exited(outside, state):
    folder = make_set(outside)
    docker = restoring(states={state: {"server"}}) if state not in ("running", "paused") else \
        restoring(running={"db", "server"} if state == "running" else {"db"},
                  paused={"server"} if state == "paused" else set())

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED
    assert "target_fingerprint" not in docker.steps() and not WRITES & set(docker.steps())


@pytest.mark.parametrize("state", ["created", "exited"])
def test_a_created_or_exited_server_container_is_accepted(outside, state):
    folder = make_set(outside)
    assert main(["restore", "--from", str(folder)], restoring(states={state: {"server"}})) == ops.DONE


def test_a_restore_needs_the_database_running(outside):
    folder = make_set(outside)
    docker = restoring(running=set())

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED
    assert "target_fingerprint" not in docker.steps()


@pytest.mark.parametrize("bad", [LINK_TAR, HOSTILE_TAR], ids=["link", "damaged-header-then-link"])
def test_a_set_with_an_unsafe_tar_is_refused_before_docker_is_reached(outside, bad):
    folder = make_set(outside)
    (folder / "media.tar").write_bytes(bad)
    rewrite_manifest(folder, lambda manifest: manifest["files"]["media.tar"].update(
        sha256=ops.sha256(folder / "media.tar"), bytes=len(bad)))
    docker = restoring()

    assert main(["restore", "--from", str(folder), "--check-only"], docker) == ops.REFUSED
    assert docker.calls == []


@pytest.mark.parametrize("change", [_no_files, _other_name, _format_one, _other_project],
                         ids=lambda change: change.__name__.strip("_"))
def test_a_restore_refuses_a_manifest_that_does_not_describe_its_own_set(outside, change):
    folder = make_set(outside)
    rewrite_manifest(folder, change)
    docker = restoring()

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED
    assert docker.calls == []


@pytest.mark.parametrize("damage", ["missing-manifest", "missing-file", "size", "changed-byte"])
def test_a_restore_refuses_a_set_whose_files_do_not_match_before_docker_is_reached(outside, damage):
    folder = make_set(outside)
    if damage == "missing-manifest":
        (folder / "manifest.json").unlink()
    elif damage == "missing-file":
        (folder / "database.dump").unlink()
    elif damage == "size":
        (folder / "logs.tar").write_bytes(LOGS_TAR + b"\0" * 512)
    else:
        data = bytearray((folder / "database.dump").read_bytes())
        data[-1] ^= 1
        (folder / "database.dump").write_bytes(bytes(data))
    docker = restoring()

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED
    assert docker.calls == []


def test_a_failed_pg_restore_says_nothing_was_written_and_goes_no_further(outside, capsys):
    folder = make_set(outside)
    docker = restoring(fail={"restore"})

    assert main(["restore", "--from", str(folder)], docker) == ops.FAILED

    assert "rolled back: nothing was written" in capsys.readouterr().out
    assert docker.steps()[-1] == "restore"


def test_row_counts_that_differ_fail_before_any_file_is_written(outside, capsys):
    folder = make_set(outside)
    wrong = fingerprint(table_rows={"users": 1, "documents": 6, "device_tokens": 0, "django_session": 0})
    docker = restoring(targets=[empty_target(), wrong])

    assert main(["restore", "--from", str(folder)], docker) == ops.FAILED

    assert "the media and logs are not written" in capsys.readouterr().out
    assert "media_extract" not in docker.steps() and "migrate" not in docker.steps()


def test_a_restore_that_leaves_a_device_token_or_session_fails(outside):
    folder = make_set(outside)
    docker = restoring(targets=[empty_target(), fingerprint()])  # the backup's own counts: tokens remain

    assert main(["restore", "--from", str(folder)], docker) == ops.FAILED
    assert "media_extract" not in docker.steps()


def test_a_media_count_that_differs_after_extraction_fails_before_migrate(outside, capsys):
    folder = make_set(outside)
    docker = restoring(targets=[empty_target(), restored(), restored(media_files={"referenced": 6, "missing": 2})])

    assert main(["restore", "--from", str(folder)], docker) == ops.FAILED

    assert "Everything is written" in capsys.readouterr().out
    assert "migrate" not in docker.steps()


def test_the_media_check_compares_with_the_manifests_own_count(outside):
    source = fingerprint(media_files={"referenced": 6, "missing": 1})
    folder = make_set(outside, FakeDocker(source=source))
    after = restored(media_files={"referenced": 6, "missing": 1})

    assert main(["restore", "--from", str(folder)], restoring(targets=[empty_target(), after, after])) == ops.DONE


def test_a_failed_extraction_names_no_file(outside, capsys):
    folder = make_set(outside)

    assert main(["restore", "--from", str(folder)], restoring(fail={"media_extract"})) == ops.FAILED

    out = capsys.readouterr().out
    assert "the media folder may hold part of the files" in out and PERSONAL_FILE_NAME not in out


# --- run: the scheduled commands ---------------------------------------------------------------------


@pytest.mark.parametrize("command", ["retry_meeting_summaries", "aggregate_knowledge_gaps", "clearsessions"])
def test_each_scheduled_command_runs_in_the_running_server_and_is_logged(command, tmp_path):
    docker = FakeDocker()

    assert main(["run", command, "--log-dir", str(tmp_path)], docker) == ops.DONE

    assert docker.steps() == ["scheduled"]
    assert docker.call("scheduled").args == ["exec", "-T", "server", "python", "manage.py", command]
    lines = (tmp_path / f"{command}.log").read_text(encoding="utf-8").splitlines()
    assert lines[0].endswith(f"start {command}") and lines[-1].endswith("exit 0")
    assert datetime.datetime.fromisoformat(lines[0].split(" ", 1)[0])


def test_a_scheduled_command_skips_while_a_backup_holds_the_pause(tmp_path):
    ops.write_pause_marker(datetime.datetime.now(datetime.timezone.utc))
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["run", "clearsessions"], docker) == ops.FAILED
    assert "scheduled" not in docker.steps() and "unpause" not in docker.steps()


def test_a_scheduled_command_unpauses_a_server_left_paused_then_runs():
    docker = FakeDocker(running={"db", "proxy"}, paused={"server"})

    assert main(["run", "clearsessions"], docker) == ops.DONE
    assert docker.steps() == ["unpause", "scheduled"]


def test_a_scheduled_command_that_fails_exits_one():
    assert main(["run", "clearsessions"], FakeDocker(fail={"scheduled"})) == ops.FAILED


def test_no_other_command_can_be_scheduled():
    with pytest.raises(SystemExit):
        main(["run", "flush"])


# --- Round 2: the session check everywhere, and a set's own consistency (the security review's N1) ------


@pytest.mark.parametrize("argv", [
    ["ports"], ["up"], ["unpause"], ["backup", "--destination", "<destination>"], ["verify", "--from", "<set>"],
    ["restore", "--from", "<set>"], ["run", "clearsessions"],
], ids=lambda argv: argv[0])
def test_every_subcommand_that_calls_docker_refuses_a_session_variable_before_any_docker_call(argv, outside, tmp_path,
                                                                                                capsys):
    argv = [part.replace("<destination>", str(outside)).replace("<set>", str(tmp_path / "20261207T163000Z"))
            for part in argv]
    docker = FakeDocker()

    assert main(argv, docker, environ={"CALLREADY_DB_NAME": "postgres-db-value"}) == ops.REFUSED

    out = capsys.readouterr().out
    assert docker.calls == []
    assert "CALLREADY_DB_NAME" in out and "postgres-db-value" not in out
    assert not outside.exists() and not ops.PAUSE_MARKER.exists()


def test_a_backup_whose_fingerprint_names_another_database_keeps_no_set(outside, capsys):
    """The reviewer's case: a one-off container's DATABASE_URL followed a session variable, while
    pg_dump in the database container did not."""
    docker = FakeDocker(source=fingerprint(database="postgres"))

    assert main(["backup", "--destination", str(outside)], docker) == ops.FAILED

    out = capsys.readouterr().out
    assert "The fingerprint names the database 'postgres'; the database container names 'callready_hosted'." in out
    assert "No set was kept." in out
    assert list(outside.iterdir()) == [] and "unpause" in docker.steps() and not ops.PAUSE_MARKER.exists()


def test_a_backup_whose_fingerprint_counts_other_tables_than_the_dump_keeps_no_set(outside, capsys):
    docker = FakeDocker(source=fingerprint(table_rows={}, vector_columns={}, row_models={}))

    assert main(["backup", "--destination", str(outside)], docker) == ops.FAILED

    assert "The fingerprint counts 0 table(s); the dump lists 4." in capsys.readouterr().out
    assert list(outside.iterdir()) == []


def test_a_set_whose_fingerprint_does_not_name_the_containers_database_is_refused_before_docker(outside):
    folder = make_set(outside)
    rewrite_manifest(folder, lambda manifest: manifest["fingerprint"].update(database="postgres", table_rows={}))

    for argv in (["verify", "--from", str(folder)], ["restore", "--from", str(folder), "--check-only"]):
        docker = restoring() if argv[0] == "restore" else FakeDocker()
        assert main(argv, docker) == ops.REFUSED
        assert docker.calls == []


def test_a_set_whose_dump_lists_other_tables_than_its_fingerprint_is_refused_before_anything_is_written(outside,
                                                                                                         capsys):
    folder = make_set(outside)
    rewrite_manifest(folder, lambda manifest: (manifest.update(postgres_db="postgres"),
                                               manifest["fingerprint"].update(database="postgres", table_rows={})))

    assert main(["verify", "--from", str(folder)], FakeDocker()) == ops.REFUSED
    docker = restoring()
    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED

    assert docker.steps() == ["list", "parse"] and not WRITES & set(docker.steps())
    assert "the dump lists 4" in capsys.readouterr().out


def test_a_dump_whose_tables_data_differ_from_the_manifest_is_refused(outside):
    folder = make_set(outside)
    assert main(["verify", "--from", str(folder)], FakeDocker(restore_list=listing(data=("users",)))) == ops.REFUSED


def test_a_restore_whose_target_fingerprint_names_another_database_is_refused_without_d131(outside, capsys):
    folder = make_set(outside)
    docker = restoring(postgres_db=b"another_database")

    assert main(["restore", "--from", str(folder)], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert "pg_restore would write into the database container's 'another_database'" in out and "D-131" not in out
    assert not WRITES & set(docker.steps())


def test_a_manifest_without_the_containers_database_name_is_refused(outside):
    folder = make_set(outside)
    rewrite_manifest(folder, lambda manifest: manifest.pop("postgres_db"))
    assert main(["verify", "--from", str(folder)], FakeDocker()) == ops.REFUSED


# --- Round 2: refusals, not tracebacks ----------------------------------------------------------------------


class Exploding:
    def run(self, argv, **options):
        raise RuntimeError(f"C:\\Users\\someone\\private\\path {SECRET_IN_ENV}")


def test_an_unexpected_error_is_logged_by_its_type_alone_and_exits_one(tmp_path, capsys):
    assert main(["ports"], Exploding()) == ops.FAILED
    assert main(["run", "clearsessions", "--log-dir", str(tmp_path)], Exploding()) == ops.FAILED

    out = capsys.readouterr().out
    assert "FAILED: an unexpected RuntimeError stopped ops.py ports." in out
    assert SECRET_IN_ENV not in out and "private" not in out
    logged = (tmp_path / "clearsessions.log").read_text(encoding="utf-8")
    assert "an unexpected RuntimeError stopped ops.py run" in logged and SECRET_IN_ENV not in logged


def test_a_tar_member_with_an_infinite_mtime_is_refused_not_a_traceback(outside, tmp_path, capsys):
    path = tmp_path / "infinite.tar"
    path.write_bytes(INFINITE_MTIME_TAR)
    with tarfile.open(path) as archive:
        assert [member.mtime for member in archive] == [float("inf")]

    with pytest.raises(ops.UnsafeTar):
        ops.tar_check(path)
    assert main(["backup", "--destination", str(outside)], FakeDocker(media_tar=INFINITE_MTIME_TAR)) == ops.FAILED
    assert "unexpected" not in capsys.readouterr().out


@pytest.mark.parametrize("entry", ["not-an-object", {"sha256": "x", "bytes": "123"}, {"bytes": 1}, None],
                         ids=["string", "bytes-as-text", "no-hash", "null"])
def test_a_manifest_whose_file_entries_are_not_a_size_and_a_hash_is_refused(outside, entry, capsys):
    folder = make_set(outside)
    rewrite_manifest(folder, lambda manifest: manifest["files"].update({"media.tar": entry}))
    docker = FakeDocker()

    assert main(["verify", "--from", str(folder)], docker) == ops.REFUSED
    assert docker.calls == [] and "unexpected" not in capsys.readouterr().out


@pytest.mark.parametrize(("line", "phrase"), [
    (f'SECRET_KEY="{SECRET_IN_ENV}', "opens a quote it does not close"),
    (f"SECRET_KEY='{SECRET_IN_ENV}", "opens a quote it does not close"),
    (f"SECRET_KEY: {SECRET_IN_ENV}", "is written 'SECRET_KEY: value'; a line here is NAME=value"),
    ("VOYAGE_BASE_URL=https://example.com/v1", "the provider's address is never taken from deploy/.env"),
    ("FLM_BASE_URL=http://192.0.2.1:8625/v1", "the provider's address is never taken from deploy/.env"),
    ("COMPOSE_PROFILES=extra", "Compose's own settings are never taken from deploy/.env"),
    ("CSRF_TRUSTED_ORIGINS=https://other.example.com", "CSRF_TRUSTED_ORIGINS is not empty"),
], ids=["double-quote-open", "single-quote-open", "colon", "voyage-url", "flm-url", "compose-name", "csrf-origin"])
def test_more_env_lines_are_refused_by_name(isolated, line, phrase, capsys):
    isolated.write_text(VALID_ENV + line + "\n", encoding="utf-8")
    docker = FakeDocker()

    assert main(["ports"], docker) == ops.REFUSED

    out = capsys.readouterr().out
    assert phrase in out and SECRET_IN_ENV not in out and "other.example.com" not in out
    assert docker.calls == []


@pytest.mark.parametrize("value", ["", '""', "''", " # nothing"])
def test_an_empty_csrf_trusted_origins_is_accepted(isolated, value):
    isolated.write_text(VALID_ENV.replace("CSRF_TRUSTED_ORIGINS=\n", f"CSRF_TRUSTED_ORIGINS={value}\n"),
                        encoding="utf-8")
    assert main(["ports"]) == ops.DONE


def test_onedrive_is_compared_with_links_and_junctions_resolved_too(outside, tmp_path, monkeypatch):
    """A destination that reaches OneDrive through a junction is refused. The resolved path is a
    stand-in: nothing is written into a synced folder."""
    onedrive = tmp_path / "OneDrive"
    through_a_junction = tmp_path / "looks-elsewhere"
    monkeypatch.setattr(ops, "real", lambda path: str(onedrive / "CallReady")
                        if Path(path) == through_a_junction else os.path.realpath(path))
    docker = FakeDocker()

    assert main(["backup", "--destination", str(through_a_junction)], docker,
                environ={"OneDrive": str(onedrive)}) == ops.REFUSED
    assert docker.calls == [] and not through_a_junction.exists()


# --- Round 3: the deploy/.env line check wherever a container is started from it ---------------------------


BARE_PROVIDER = "AI_PROVIDER\n"  # takes the session's value when Compose starts a container (run 06a)


@pytest.mark.parametrize("command", ["backup", "restore", "restore --check-only"])
def test_backup_and_restore_refuse_a_bare_name_in_deploy_env_before_any_docker_call(command, isolated, outside,
                                                                                      tmp_path, capsys):
    """The security review of S3-4a, round 3: a bare AI_PROVIDER line added after the last `ops.py up`
    would give the fingerprint's one-off container the session's provider."""
    folder = make_set(tmp_path / "earlier")
    isolated.write_text(VALID_ENV + BARE_PROVIDER, encoding="utf-8")
    argv = {"backup": ["backup", "--destination", str(outside)],
            "restore": ["restore", "--from", str(folder)],
            "restore --check-only": ["restore", "--from", str(folder), "--check-only"]}[command]
    docker = restoring() if command.startswith("restore") else FakeDocker()

    assert main(argv, docker, environ={"AI_PROVIDER": "flm"}) == ops.REFUSED

    out = capsys.readouterr().out
    line = VALID_ENV.count("\n") + 1
    assert f"line {line} is a bare name (AI_PROVIDER), which takes its value from the session." in out
    assert "flm" not in out
    assert docker.calls == [] and not outside.exists() and not ops.PAUSE_MARKER.exists()


@pytest.mark.parametrize("line", [f'SECRET_KEY="{SECRET_IN_ENV}', "VOYAGE_BASE_URL=https://example.com/v1",
                                  "export AI_PROVIDER=flm", "EMBEDDING_MODEL=$OTHER"],
                         ids=["open-quote", "provider-url", "export", "dollar"])
def test_backup_refuses_every_line_the_prestart_check_refuses(line, isolated, outside):
    isolated.write_text(VALID_ENV + line + "\n", encoding="utf-8")
    docker = FakeDocker()
    assert main(["backup", "--destination", str(outside)], docker) == ops.REFUSED
    assert docker.calls == [] and not outside.exists()


def test_backup_and_restore_refuse_without_deploy_env(isolated, outside, tmp_path):
    folder = make_set(tmp_path / "earlier")
    isolated.unlink()
    for argv, docker in ((["backup", "--destination", str(outside)], FakeDocker()),
                         (["restore", "--from", str(folder)], restoring())):
        assert main(argv, docker) == ops.REFUSED
        assert docker.calls == []


def test_verify_and_run_start_no_container_from_deploy_env_and_do_not_check_it(isolated, outside, tmp_path):
    """verify runs pg_restore by exec in the database container, and run its command by exec in the
    running server: both containers' environments were fixed when `ops.py up` created them, after its
    check. So neither refuses a line `up` would refuse."""
    folder = make_set(outside)
    isolated.write_text(VALID_ENV + BARE_PROVIDER, encoding="utf-8")

    verifying = FakeDocker()
    assert main(["verify", "--from", str(folder)], verifying) == ops.DONE
    assert {call.args[0] for call in verifying.calls} == {"exec"}
    running = FakeDocker()
    assert main(["run", "clearsessions", "--log-dir", str(tmp_path / "logs")], running) == ops.DONE
    assert "run" not in {call.args[0] for call in running.calls} and "up" not in {call.args[0] for call in running.calls}


def test_the_prestart_check_still_refuses_the_same_line(isolated):
    isolated.write_text(VALID_ENV + BARE_PROVIDER, encoding="utf-8")
    for argv in (["ports"], ["up"]):
        docker = FakeDocker()
        assert main(argv, docker) == ops.REFUSED
        assert docker.calls == []
