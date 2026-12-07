"""The hosted stack's operations: secrets, checks, start, backup, restore and the scheduled commands (CallReady S3-4a, CR-07).

The runbook is ``docs/deployment.md`` at the repository's root; this script is what its steps call.
It runs on the host, outside every container, with the Python standard library only, so the same
file serves this Windows machine now (the checkout's ``.venv``) and a Linux VM later (``python3``).
It is not in the server's image: ``backend/.dockerignore`` lets in only the files it lists.

Subcommands::

    make-env                      write deploy/.env from deploy/.env.example, with new secrets
    ports [--lan]                 the pre-start check: print the ports Compose would publish
    up [--lan] [SERVICE ...]      the pre-start check, then start the stack (or the services named)
    unpause                       unpause a server a stopped backup left paused
    backup --destination DIR      back up the database, the uploaded files and the logs
    verify --from SET             check one backup set without restoring it
    restore --from SET            restore a set into an empty server, after the D-131 check
    run COMMAND                   run one of the three scheduled management commands

``backup`` and ``run`` also take ``--log-dir DIR``: every line they print is appended there, with
the time, to ``backup.log`` or to ``<COMMAND>.log``.

**Every Docker call names this stack.** It is ``docker compose -p callready-hosted
--project-directory <this folder> -f <this folder>/compose.yml`` (and ``-f compose.lan.yml`` for
``ports --lan`` and ``up --lan``), followed by one of seven Compose subcommands, each in one fixed
form: ``config``, ``ps``, ``exec -T``, ``run --rm --no-deps -T``, ``pause server``, ``unpause
server`` and ``up -d [db|server|proxy ...]``, the last only from ``up``. Any other is refused before
Docker is reached. There is no ``down``, ``rm``, ``stop``, ``restart``, ``kill``, ``volume`` or
``prune`` here: nothing this script runs removes a volume or a network. The containers it removes
are the one-off containers of ``run --rm``, and any container ``up -d`` recreates because its
configuration changed, as Compose does. ``-T`` keeps a terminal from coming between a binary stream
and the file it goes to (C-22, F1). This is Python, not PowerShell, because Windows PowerShell 5.1
corrupts redirected binary output (C-22, G).

**Exit status.** 0 done; 1 failed; 2 refused. A refusal writes nothing, anywhere. An error of any
other kind is logged by its type alone, with a fixed sentence, and exits 1, so that a scheduled run
under ``pythonw.exe`` leaves a line in its log.

**Which subcommand runs which check.**

- **The session check, in every subcommand that calls Docker** (``ports``, ``up``, ``unpause``,
  ``backup``, ``verify``, ``restore`` and ``run``; the security review of S3-4a, round 2, item N1):
  any ``CALLREADY_...`` or ``COMPOSE_...`` variable in this process's environment is refused,
  by name, before any Docker call. Compose interpolates such a variable into what it runs, the
  database name of a one-off container's ``DATABASE_URL`` among them, while ``pg_dump`` in the
  database container does not see it. ``make-env`` calls no Docker and does not run it.
- **The ``deploy/.env`` line check, in ``ports``, ``up``, ``backup`` and ``restore``,** before any
  Docker call (the list under "The pre-start check", below; the security review of S3-4a, round 3).
  Each of these starts containers whose environment Compose reads from ``deploy/.env`` then: ``up``
  the stack's, ``backup`` the one-off server containers of the fingerprint and the two tars, and
  ``restore`` those of the target's fingerprint, ``after_restore``, the checks, the extractions and
  ``migrate``. A bare name there, such as ``AI_PROVIDER``, would give that container the session's
  value. ``verify`` does not run it: it runs ``pg_restore`` by ``exec`` in the database container,
  whose environment was fixed when ``up`` created it. Nor do ``run``, which runs its command by
  ``exec`` in the running server, created by ``up`` after this check, and ``unpause``, which starts
  nothing.
- **The rest of the pre-start check, in ``ports`` and ``up``** (below).
- **The set's own consistency, in ``backup``, ``verify`` and ``restore``,** before anything is
  written: the fingerprint names the database the database container itself names (its
  ``POSTGRES_DB``, recorded in the manifest at backup time), and counts as many tables as the
  dump's own listing has TABLE entries.

**What it never prints.** A secret or any value from ``deploy/.env``, an email address, a file name
from the media folder or a tar, or the content of a row. ``ports`` and ``up`` read ``config --format
json``, whose output carries the database password and every value of ``deploy/.env`` (C-22, A2),
keep it in memory, and print the port lines alone. ``make-env`` names the values it generated and
never shows them. A tar's own error text names files, so it is never shown or logged.

**The pre-start check** (``ports`` and ``up``; C-21's S3-4a item 9; the security review of S3-4a,
items S-M1, C-5 and C-6). It refuses, naming variables and never values:

- any ``CALLREADY_...`` or ``COMPOSE_...`` variable in this process's environment, which outranks
  ``deploy/.env`` for what ``compose.yml`` interpolates (C-21);
- in ``deploy/.env``: a line that is a bare name, a line that starts with ``export``, a value with a
  ``$`` outside single quotes, a quote that does not close on its own line (each can carry a value
  from the session to the server; C-22, A4, and S3-4a's run 06a), a line written ``NAME: value``, a
  name that is not a plain variable name, the registration switch (C-06, hosted.E007), any
  ``COMPOSE_...`` name, ``VOYAGE_BASE_URL`` and ``FLM_BASE_URL`` (which would send the provider's
  traffic, keys included, elsewhere), and a ``CSRF_TRUSTED_ORIGINS`` that is not empty;
- a value the Caddyfile pastes in as raw text that is not of its one safe form:
  ``CALLREADY_CADDY_LOCAL_CERTS`` empty or ``local_certs``; ``CALLREADY_CADDY_DEFAULT_SNI`` empty or
  ``default_sni <IPv4 address>``; ``CALLREADY_SITE_ADDRESS`` a list of ``host[:port]`` joined by
  ``", "``, with no scheme, brace, newline or other space;
- any published port but the proxy's HTTPS and plain-HTTP ports on 127.0.0.1, plus, with
  ``--lan``, the HTTPS port on one other address. Never every interface.

It warns, without refusing, of names in ``deploy/.env`` that ``deploy/.env.example`` does not hold.
``up`` starts nothing unless the check passes, and runs ``up -d`` in the same process and
environment as the check.

**The pause, and leaving it** (the security review's item C-8). ``backup`` pauses the server for
the copy. Before the pause it writes a marker, ``ops-pause.json`` in ``%LOCALAPPDATA%\\CallReady``
(on Linux ``~/.local/state/callready``), and it removes it after ``unpause``, which runs in a
``finally``. Every step inside the pause has a time limit, together ``PAUSE_BUDGET`` (95 minutes),
under the backup task's 120. ``run``, ``up`` and ``unpause`` unpause a server they find paused when
no marker younger than ``PAUSE_MARKER_STALE_AFTER`` (105 minutes) exists, and say so; with a
younger marker, a backup is taken to be running: ``run`` skips its command (exit 1), and ``up`` and
``unpause`` refuse.

**backup** (``docs/deployment.md``, "Backups"). The server is paused for the copy, a default taken
under Benjamin's go-ahead for S3-4a on 7 December 2026 (C-22), so a database row never lacks its
file: files are written before their rows commit and removed only after a delete commits
(``apps/ingestion/documents.py``, ``apps/documents/deletion.py``, ``apps/accounts/pictures.py``), so
the worst a pause can leave is a file no row names, which is never served. Before any Docker call,
and before the destination is made, it runs the session check and the ``deploy/.env`` line check.
Inside the pause:

1. ``deployment_fingerprint --skip-checks``, from a one-off server container (``exec`` fails on a
   paused container, ``run --rm`` does not: C-22, A3, and S3-4a's run 11b): provider, embedding
   model, widths, migrations and row counts (D-131), taken in the same pause as the copy. Django's
   checks are skipped there, because with the provider's keys set the start-up check calls the
   provider, and nothing calls it while the server is paused. The database container's own
   ``POSTGRES_DB`` is read before the pause.
2. ``pg_dump --format=custom --no-owner --no-privileges``, leaving out the rows of
   ``django_session`` and ``device_tokens``, which are live credentials (the security review's item
   C-3), in the database container as its own user, written through a pipe to ``database.dump``.
   A dump written through a pipe carries no data offsets, and is restored from standard input in
   one pass, in the order it was written (C-22, F1).
3. ``tar`` of the media folder and of the logs folder, each from a one-off server container. Not
   backed up: the reset-email outbox, the proxy's two volumes (which hold the local authority's
   key; C-21's S3-4a item 5) and ``deploy/.env``.

Then the set is read back: every hash; ``pg_restore --list`` and a full parse of the dump
(``pg_restore --file=/dev/null``); the fingerprint's database name against the database container's
``POSTGRES_DB``, and its count of tables against the dump's TABLE entries; and each tar, every member
checked. If any of these fails, the set's folder is deleted and the backup exits 1. Otherwise
``manifest.json`` is written, and the folder, written as ``<name>.partial``, is renamed ``<name>``:
a UTC time such as
``20261207T163000Z``, in ASCII digits. The newest ``--keep`` complete sets are kept (14 by default,
Benjamin's ruling 4 of 7 December 2026, C-22) and older ones deleted: only folders named like a set
and holding a ``manifest.json``, never the set this run wrote, never a link or junction, and never a
set named later than now, which is reported and not counted as the newest. The destination is
refused inside a git checkout and under a OneDrive folder (ruling 4: no unencrypted copy leaves the
machine).

**verify** checks a set as ``restore`` does before it writes anything, reads the dump back with
``pg_restore --list`` and parses it whole, and compares the listing with the manifest.

**restore** refuses, exit 2 and nothing written, unless every one of these holds:

- no ``CALLREADY_...`` or ``COMPOSE_...`` variable is in the session, and ``deploy/.env`` passes the
  line check ("Which subcommand runs which check", above);
- the manifest is of this format and project, its name is a set name and the folder's, and it
  lists exactly ``database.dump``, ``media.tar`` and ``logs.tar``, each matching its size and hash;
- the fingerprint names the database the container named at backup time, and the dump, listed and
  parsed whole, has as many TABLE entries as the fingerprint has tables and the manifest's count of
  tables' data;
- every member of each tar is a plain file or folder inside its folder, Python reads each tar to
  its end with nothing after it, and the counts match the manifest;
- the server container is absent, created or exited (not running, paused, restarting, removing or
  dead), and the database is running;
- the target database holds no table, its media folder is empty, and ``logs/restored-<set>`` does
  not exist;
- (D-131) the target's AI provider and embedding model are the backup's, its embedding width is the
  width of each vector column the backup holds, and every row model the backup holds is the
  target's model;
- the target's code holds every migration the backup has applied, and its PostgreSQL major version
  is not older.

Then, in this order, and what is written if a step fails (exit 1, nothing started; the target is
then discarded, never repaired):

1. Python writes a new copy of each tar holding only the members it checked, in a temporary folder
   on the host. Fails: nothing is written to the target.
2. ``pg_restore --single-transaction`` (which implies ``--exit-on-error``, C-22 F1) from standard
   input. Fails: the transaction is rolled back, and nothing is written to the target.
3. ``after_restore --confirm --skip-checks``: every device token and session deleted (C-02). A set
   made by this script holds none, so it deletes nothing, and it runs before anything else so that a
   set from elsewhere cannot leave one live. Fails: the database is loaded; media and logs are not.
4. ``check --tag embedding --fail-level WARNING``, then the fingerprint, whose row counts must be
   the manifest's (the two tables left out of the dump: 0). Fails: the database is loaded; media and
   logs are not.
5. The media folder, from the new copy. Fails: the database is loaded and the media folder may hold
   part of the files; the logs are not written.
6. The logs, into ``logs/restored-<set>``, from the new copy. Fails: the database and the media are
   written; ``logs/restored-<set>`` may hold part of the logs.
7. The fingerprint again, whose count of stored files and of those missing must be the manifest's.
   Fails: everything is written.
8. ``migrate``. Fails: everything is written; the migrations already applied stay applied.

``--check-only`` stops before step 1.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

PROJECT = "callready-hosted"
DEPLOY = Path(__file__).resolve().parent
REPOSITORY = DEPLOY.parent.parent
COMPOSE_FILE = DEPLOY / "compose.yml"
LAN_FILE = DEPLOY / "compose.lan.yml"
ENV_FILE = DEPLOY / ".env"
ENV_EXAMPLE = DEPLOY / ".env.example"

# The only Compose subcommands this script runs, each in the one form Compose.argv allows.
ALLOWED_COMPOSE_COMMANDS = frozenset({"config", "ps", "exec", "run", "pause", "unpause", "up"})
SERVICES = ("db", "server", "proxy")
SCHEDULED_COMMANDS = ("retry_meeting_summaries", "aggregate_knowledge_gaps", "clearsessions")
# A restore needs the server container absent or in one of these states (the security review's C-9).
SERVER_BUSY_STATES = ("running", "paused", "restarting", "removing", "dead")

MEDIA_DIR = "/srv/callready/media"
LOGS_DIR = "/srv/callready/logs"
DUMP = "database.dump"
MEDIA_TAR = "media.tar"
LOGS_TAR = "logs.tar"
MANIFEST = "manifest.json"
SET_FILES = frozenset({DUMP, MEDIA_TAR, LOGS_TAR})
# ASCII digits only: \d alone would match other scripts' digits (the security review's C-4).
SET_NAME = re.compile(r"\d{8}T\d{6}Z", re.ASCII)
PARTIAL_SUFFIX = ".partial"
LOCK_NAME = ".ops.lock"
LOCK_STALE_AFTER = datetime.timedelta(hours=6)
DEFAULT_KEEP = 14
# 2 since the dump leaves out the credential tables' rows; 3 since the manifest records the database
# container's database name and the dump's count of tables (the security review of S3-4a, round 2).
# A set of an earlier format is refused.
MANIFEST_FORMAT = 3
# The tables whose rows are live credentials: never in a dump, and empty after a restore (C-02).
SIGNED_OUT_TABLES = ("device_tokens", "django_session")
GENERATED = ("CALLREADY_DB_PASSWORD", "SECRET_KEY")
UNSAFE_IN_VALUE = re.compile(r"[\s$#'\"\\`]")
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*", re.ASCII)
DEFAULT_SNI = re.compile(r"default_sni (\d{1,3}(?:\.\d{1,3}){3})", re.ASCII)
LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
SITE_ITEM = re.compile(rf"{LABEL}(?:\.{LABEL})*(?::\d{{1,5}})?", re.ASCII)
ONEDRIVE_VARIABLES = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")

PG_DUMP = (
    'exec pg_dump -U "$POSTGRES_USER" --format=custom --no-owner --no-privileges '
    "--exclude-table-data=public.django_session --exclude-table-data=public.device_tokens "
    '--dbname="$POSTGRES_DB"'
)
PG_RESTORE = (
    'exec pg_restore -U "$POSTGRES_USER" --no-owner --no-privileges --single-transaction '
    '--dbname="$POSTGRES_DB"'
)
PG_RESTORE_LIST = "exec pg_restore --list"
PG_RESTORE_PARSE = "exec pg_restore --file=/dev/null"
LOGS_EXTRACT = 'mkdir "$1" && exec tar -C "$1" -xf -'

# Time limits, in seconds. Inside the pause they add up to PAUSE_BUDGET, under the backup task's
# 120 minutes (register_schedules.ps1), so that unpause always runs.
SHORT = 300
FINGERPRINT_TIMEOUT = 600
DUMP_TIMEOUT = 2700
MEDIA_TAR_TIMEOUT = 1800
LOGS_TAR_TIMEOUT = 600
PAUSE_BUDGET = FINGERPRINT_TIMEOUT + DUMP_TIMEOUT + MEDIA_TAR_TIMEOUT + LOGS_TAR_TIMEOUT
PAUSE_MARKER_STALE_AFTER = datetime.timedelta(seconds=PAUSE_BUDGET + 600)
LONG = 7200

REFUSED = 2
FAILED = 1
DONE = 0

D131 = (
    "Nothing was written. A database keeps the AI provider it was set up with (D-131), so a backup "
    "is restored only onto a server set up with the same provider and embedding model. Re-ingesting "
    "on this server instead of restoring needs Benjamin's word (S3-6)."
)
DISCARD = ("Do not start this server: discard the target (new pgdata and media volumes, and no "
           "logs/restored-<set> folder) and restore again.")
# The database container's own name for its database, read in its own shell.
POSTGRES_DB_NAME = 'printf %s "$POSTGRES_DB"'
# A TABLE entry of `pg_restore --list`: "<id>; <oid> <oid> TABLE <schema> <name> <owner>".
TOC_TABLE = re.compile(r"^\d+; \d+ \d+ TABLE (\S+) (\S+)", re.MULTILINE | re.ASCII)
# Names deploy/.env may never set (the security review of S3-4a, round 2): Compose's own settings,
# and the provider's endpoints, which would send its traffic, keys included, elsewhere.
REFUSED_NAMES = ("VOYAGE_BASE_URL", "FLM_BASE_URL")
# Allowed only empty: an entry would let another origin make unsafe requests (C-21, finding 5).
EMPTY_ONLY_NAMES = ("CSRF_TRUSTED_ORIGINS",)


class Refused(Exception):
    """Refused before anything was written. The message says why."""


class Failed(Exception):
    """Something ran and did not succeed. The message says what, and what was written."""


class UnsafeTar(Exception):
    """A tar that is not only plain files and folders inside its folder, read to its end."""


def state_dir(environ=os.environ) -> Path:
    if environ.get("LOCALAPPDATA"):
        return Path(environ["LOCALAPPDATA"]) / "CallReady"
    return Path(environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "callready"


PAUSE_MARKER = state_dir() / "ops-pause.json"


# --- Running Docker ----------------------------------------------------------------------------------


@dataclass
class Result:
    returncode: int
    stdout: bytes
    stderr: bytes

    def text(self) -> str:
        return self.stdout.decode("utf-8", errors="replace")


class Runner:
    """Runs one ``docker`` command, with a list of arguments and no shell. The suite replaces it."""

    def __init__(self, executable: str | None = None):
        self.executable = executable or shutil.which("docker") or "docker"

    def run(self, argv: list[str], *, stdin: Path | None = None, stdout: Path | None = None,
            timeout: int = SHORT) -> Result:
        # No console window when run from a scheduled task by pythonw.exe (Windows only).
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with contextlib.ExitStack() as files:
            source = files.enter_context(open(stdin, "rb")) if stdin else subprocess.DEVNULL
            sink = files.enter_context(open(stdout, "xb")) if stdout else subprocess.PIPE
            try:
                completed = subprocess.run([self.executable, *argv], stdin=source, stdout=sink,
                                           stderr=subprocess.PIPE, check=False, timeout=timeout,
                                           creationflags=flags)
            except subprocess.TimeoutExpired:
                raise Failed(f"'docker {' '.join(argv[7:10])} ...' did not finish within {timeout} s.") from None
        return Result(completed.returncode, completed.stdout or b"", completed.stderr or b"")


class Compose:
    """``docker compose`` for this stack, and only the seven subcommands above, each in one form."""

    def __init__(self, runner: Runner, *, lan: bool = False):
        self.runner = runner
        self.lan = lan

    def argv(self, *args: str) -> list[str]:
        if not args or args[0] not in ALLOWED_COMPOSE_COMMANDS:
            raise Refused(f"ops.py runs no 'docker compose {args[0] if args else ''}'.")
        command = args[0]
        if command == "exec" and (len(args) < 3 or args[1] != "-T"):
            raise ValueError("exec is always 'exec -T <service> ...'")
        if command == "run" and (len(args) < 5 or list(args[1:4]) != ["--rm", "--no-deps", "-T"]):
            raise ValueError("run is always 'run --rm --no-deps -T <service> ...'")
        if command in ("pause", "unpause") and list(args[1:]) != ["server"]:
            raise ValueError(f"{command} is always '{command} server'")
        if command == "up" and (len(args) < 2 or args[1] != "-d" or not set(args[2:]) <= set(SERVICES)):
            raise ValueError("up is always 'up -d [db|server|proxy ...]'")
        files = ["-f", str(COMPOSE_FILE)] + (["-f", str(LAN_FILE)] if self.lan else [])
        return ["compose", "-p", PROJECT, "--project-directory", str(DEPLOY), *files, *args]

    def __call__(self, *args: str, stdin: Path | None = None, stdout: Path | None = None,
                 check: bool = True, timeout: int = SHORT, quiet_errors: bool = False) -> Result:
        result = self.runner.run(self.argv(*args), stdin=stdin, stdout=stdout, timeout=timeout)
        if check and result.returncode != 0:
            detail = ("its error text is not shown, because it names files" if quiet_errors
                      else result.stderr.decode("utf-8", errors="replace").strip()[-800:])
            raise Failed(f"'docker compose {' '.join(args[:4])} ...' exited {result.returncode}: {detail}")
        return result

    def services(self, status: str) -> set[str]:
        return set(self("ps", "--status", status, "--services").text().split())


class Log:
    """Each line to standard output, and with the time to a log file when one is named."""

    def __init__(self, path: Path | None = None):
        self.path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, text: str) -> None:
        for line in text.rstrip("\n").splitlines() or [""]:
            print(line, flush=True)
            if self.path is not None:
                stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                with open(self.path, "a", encoding="utf-8") as file:
                    file.write(f"{stamp} {line}\n")


# --- Small helpers -----------------------------------------------------------------------------------


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def is_link(path: Path) -> bool:
    return path.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def inside_checkout(path: Path) -> Path | None:
    """The git checkout ``path`` is inside, or None."""
    for folder in (path, *path.parents):
        if (folder / ".git").exists():
            return folder
    return None


def is_under(path: Path, root: Path) -> bool:
    child = os.path.normcase(os.path.abspath(path))
    parent = os.path.normcase(os.path.abspath(root)).rstrip("\\/")
    return child == parent or child.startswith(parent + os.sep)


def real(path) -> str:
    """The path with links and junctions resolved, as far as it exists."""
    return os.path.realpath(path)


def is_under_either(path: Path, root: Path) -> bool:
    """Under ``root`` as given, or once links and junctions on either side are resolved."""
    return is_under(path, root) or is_under(Path(real(path)), Path(real(root)))


def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def set_name(moment: datetime.datetime) -> str:
    return moment.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def read_fingerprint(result: Result) -> dict:
    """The JSON line ``deployment_fingerprint`` printed. Warnings go to standard error."""
    lines = [line for line in result.text().splitlines() if line.startswith("{")]
    if not lines:
        raise Failed("deployment_fingerprint printed no JSON line.")
    return json.loads(lines[-1])


def git_commit() -> str | None:
    """The checkout's HEAD, read only. None where git or the checkout is absent."""
    git = shutil.which("git")
    if git is None:
        return None
    completed = subprocess.run([git, "-C", str(REPOSITORY), "rev-parse", "HEAD"], capture_output=True,
                               text=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


# --- Tars: what is checked is what is extracted (the security review's C-1) --------------------------


PLAIN_FILE_TYPES = (tarfile.REGTYPE, tarfile.AREGTYPE)


def _member_is_safe(member: tarfile.TarInfo) -> bool:
    if member.type != tarfile.DIRTYPE and member.type not in PLAIN_FILE_TYPES:
        return False
    if not isinstance(member.mtime, (int, float)) or not math.isfinite(member.mtime):
        return False  # a PAX header can give mtime=inf (the security review of S3-4a, round 2)
    name = member.name
    if any(ord(character) < 32 for character in name) or "\\" in name or re.match(r"[A-Za-z]:", name):
        return False
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts


def tar_check(path: Path) -> dict:
    """Counts of a tar's members, once every member is a plain file or folder inside the folder, every
    file's data lies inside the file, and nothing but zeros follows the end Python read. Python's
    reader stops at a damaged header where GNU tar skips it and goes on, so data after that end is
    refused. No member is named: a name in the media folder carries the uploaded file's own name."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as file:
            with tarfile.open(fileobj=file, mode="r:") as archive:
                members = list(archive)
                end = archive.offset
            file.seek(end)
            rest = file.read()
    except (tarfile.TarError, OSError, EOFError, ValueError, OverflowError):
        raise UnsafeTar(f"{path.name} cannot be read as a tar.") from None
    unsafe = sum(1 for member in members if not _member_is_safe(member))
    if unsafe:
        raise UnsafeTar(f"{path.name} holds {unsafe} member(s) that are not plain files or folders inside the folder.")
    if any(member.offset_data + member.size > size for member in members if member.type in PLAIN_FILE_TYPES):
        raise UnsafeTar(f"{path.name} ends inside a file's data.")
    if rest.strip(b"\0"):
        raise UnsafeTar(f"{path.name} holds data after the end Python read, such as a damaged header.")
    files = [member for member in members if member.type in PLAIN_FILE_TYPES]
    return {"files": len(files), "folders": len(members) - len(files),
            "file_bytes": sum(member.size for member in files)}


def write_checked_copy(path: Path, target: Path) -> None:
    """A new tar of the members ``tar_check`` accepted, with fresh headers: plain files (0644) and
    folders (0755), relative names, no owner. This copy, never the set's own tar, is what a restore
    extracts."""
    tar_check(path)
    try:
        with open(path, "rb") as file, tarfile.open(fileobj=file, mode="r:") as source, \
                tarfile.open(target, "w", format=tarfile.PAX_FORMAT) as copy:
            for member in source:
                name = PurePosixPath(member.name).as_posix()
                if name == ".":
                    continue
                info = tarfile.TarInfo(name)
                info.mtime = int(member.mtime)
                if member.type == tarfile.DIRTYPE:
                    info.type, info.mode = tarfile.DIRTYPE, 0o755
                    copy.addfile(info)
                else:
                    info.size, info.mode = member.size, 0o644
                    copy.addfile(info, source.extractfile(member))
    except (tarfile.TarError, OSError, EOFError, ValueError, OverflowError):
        raise UnsafeTar(f"{path.name} could not be copied member by member.") from None


# --- make-env ----------------------------------------------------------------------------------------


def make_env(example: Path | None = None, target: Path | None = None, *, log: Log) -> int:
    """Write ``target`` from ``example`` with the two generated secrets, showing neither. The file is
    written with LF line endings whatever the example's are: a working copy of the example may have
    CRLF on Windows, and git stores LF."""
    example, target = example or ENV_EXAMPLE, target or ENV_FILE
    if target.exists():
        raise Refused(f"{target} already exists. It is never overwritten; a new one is a new set of secrets.")
    text = example.read_bytes().decode("utf-8").replace("\r\n", "\n")
    newline = "\n"
    lines = text.split(newline)
    generated = {"CALLREADY_DB_PASSWORD": secrets.token_hex(32), "SECRET_KEY": secrets.token_urlsafe(64)}
    for key, value in generated.items():
        assert not UNSAFE_IN_VALUE.search(value)
        places = [index for index, line in enumerate(lines) if line == f"{key}="]
        if len(places) != 1:
            raise Refused(f"{example.name} must hold exactly one empty line '{key}=', and holds {len(places)}.")
        lines[places[0]] = f"{key}={value}"
    with open(target, "x", encoding="utf-8", newline="") as file:
        file.write(newline.join(lines))
    log(f"Wrote {target}.")
    log(f"Generated {' and '.join(GENERATED)} there; they are not shown.")
    log("ANTHROPIC_API_KEY and VOYAGE_API_KEY are empty: paste each from its own console yourself.")
    return DONE


# --- The pre-start check (ports and up) --------------------------------------------------------------


def _dollar_outside_single_quotes(value: str) -> bool:
    value = value.lstrip()
    if value.startswith("'"):
        end = value.find("'", 1)
        if end != -1:
            return "$" in value[end + 1:]
    return "$" in value


def env_names(path: Path) -> list[str]:
    """The names a .env file sets, in order. Comment lines and blank lines are skipped."""
    names = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            names.append(line.split("=", 1)[0].strip())
    return names


def _quote_closes(value: str) -> bool:
    """False when the value opens a quote it does not close on the same line: Compose would read the
    next lines into it, past this check (the security review of S3-4a, round 2)."""
    value = value.lstrip()
    if not value or value[0] not in "'\"":
        return True
    quote, index = value[0], 1
    while index < len(value):
        if quote == '"' and value[index] == "\\":
            index += 2
            continue
        if value[index] == quote:
            return True
        index += 1
    return False


def _is_empty(value: str) -> bool:
    value = value.strip()
    if value.startswith("#"):
        return True
    if value[:1] in ("'", '"'):
        return value[1:value.find(value[0], 1)].strip() == "" if value.find(value[0], 1) > 0 else False
    return value.split(" #", 1)[0].strip() == ""


def env_file_problems(path: Path) -> list[str]:
    """What in ``deploy/.env`` could carry a value from the session to the server, is not a line of
    the form NAME=value, or sets a name the stack never takes from it. Names only, never a value."""
    problems = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if re.match(r"export\s", line):
            problems.append(f"line {number} starts with 'export'.")
            continue
        if "=" not in line:
            colon = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\s*:.*", line, re.ASCII)
            if colon:
                problems.append(f"line {number} is written '{colon.group(1)}: value'; a line here is NAME=value.")
            else:
                shown = line if VARIABLE_NAME.fullmatch(line) else "a line that is not a variable name"
                problems.append(f"line {number} is a bare name ({shown}), which takes its value from the session.")
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        if not VARIABLE_NAME.fullmatch(name):
            problems.append(f"line {number}'s name is not a plain variable name.")
            continue
        if not _quote_closes(value):
            problems.append(f"{name}'s value opens a quote it does not close on line {number}.")
        if _dollar_outside_single_quotes(value):
            problems.append(f"{name}'s value holds a $ outside single quotes, which Compose interpolates.")
        if name.upper() == "REGISTRATION_OPEN":
            problems.append(f"{name} is set: registration stays closed here (C-06, hosted.E007).")
        if name.upper().startswith("COMPOSE_"):
            problems.append(f"{name} is set: Compose's own settings are never taken from deploy/.env.")
        if name in REFUSED_NAMES:
            problems.append(f"{name} is set: the provider's address is never taken from deploy/.env.")
        if name in EMPTY_ONLY_NAMES and not _is_empty(value):
            problems.append(f"{name} is not empty: an unsafe request is accepted from the site's own origin only.")
    return problems


def refuse_session_variables(environ) -> None:
    """The session check, first in every subcommand that calls Docker (N1)."""
    session = sorted(name for name in environ if name.upper().startswith(("CALLREADY_", "COMPOSE_")))
    if session:
        raise Refused(
            "These variables are set in this session and outrank deploy/.env for what compose.yml "
            f"interpolates: {', '.join(session)}. Remove each (Remove-Item Env:NAME) or open a new "
            "session. Nothing was run."
        )


def caddy_value_problems(environment: dict) -> list[str]:
    """The three values the Caddyfile pastes in as raw text, each in its one safe form (C-6)."""
    problems = []
    local_certs = str(environment.get("CALLREADY_CADDY_LOCAL_CERTS") or "")
    if local_certs not in ("", "local_certs"):
        problems.append("CALLREADY_CADDY_LOCAL_CERTS must be empty or 'local_certs'.")
    default_sni = str(environment.get("CALLREADY_CADDY_DEFAULT_SNI") or "")
    if default_sni:
        match = DEFAULT_SNI.fullmatch(default_sni)
        try:
            valid = bool(match) and bool(ipaddress.IPv4Address(match.group(1)))
        except ValueError:
            valid = False
        if not valid:
            problems.append("CALLREADY_CADDY_DEFAULT_SNI must be empty or 'default_sni <IPv4 address>'.")
    site = str(environment.get("CALLREADY_SITE_ADDRESS") or "")
    if not site or not all(SITE_ITEM.fullmatch(item) for item in site.split(", ")):
        problems.append("CALLREADY_SITE_ADDRESS must be host[:port] items joined by ', ', with no scheme, "
                        "brace, newline or other space.")
    return problems


def _published(port: dict) -> str:
    return str(port.get("published", ""))


def refuse_env_file(env_file: Path | None = None) -> None:
    """The ``deploy/.env`` line check, in every subcommand that starts a container from that file
    (``ports`` before ``up``, ``up``, ``backup`` and ``restore``), before any Docker call. A bare name
    there, such as ``AI_PROVIDER``, gives a new container the session's value (S3-4a's run 06a), and
    a one-off container's fingerprint would then report the session's provider (the security review
    of S3-4a, round 3)."""
    env_file = env_file or ENV_FILE
    if not env_file.is_file():
        raise Refused(f"{env_file} does not exist. Make it with 'ops.py make-env' (docs/deployment.md, section 4).")
    problems = env_file_problems(env_file)
    if problems:
        raise Refused("deploy/.env: " + " ".join(problems) + " Write every line as NAME=value.")


def prestart(compose: Compose, *, environ: dict, log: Log, env_file: Path | None = None,
             example: Path | None = None) -> None:
    """The pre-start check. Refuses (Refused) or returns, having printed the published ports."""
    env_file, example = env_file or ENV_FILE, example or ENV_EXAMPLE
    refuse_session_variables(environ)
    refuse_env_file(env_file)
    unknown = sorted(set(env_names(env_file)) - set(env_names(example)))
    if unknown:
        log(f"Warning: deploy/.env sets names deploy/.env.example does not hold: {', '.join(unknown)}.")
    config = json.loads(compose("config", "--format", "json").stdout)
    services = config.get("services", {})
    proxy_environment = dict(services.get("proxy", {}).get("environment") or {})
    caddy_problems = caddy_value_problems(proxy_environment)
    http_port = str(proxy_environment.get("CALLREADY_HTTP_PORT", ""))
    mappings, lines = [], []
    for name in sorted(services):
        for port in services[name].get("ports") or []:
            host = port.get("host_ip") or ""
            mappings.append((name, host, _published(port), str(port.get("target", ""))))
            lines.append(f"{name}: {host or '(every interface)'}:{_published(port)} -> "
                         f"{port.get('target', '')}/{port.get('protocol', 'tcp')}")
    del config, services, proxy_environment
    for line in lines:
        log(line)
    problems = list(caddy_problems)
    for name, host, published, target in mappings:
        if name != "proxy":
            problems.append(f"{name} publishes a port; only the proxy may (C-03).")
        if host in ("", "0.0.0.0", "::", "[::]"):
            problems.append(f"{name} publishes {published} on every interface.")
        if target == http_port and host != "127.0.0.1":
            problems.append("the plain-HTTP port is not on 127.0.0.1 (Benjamin's ruling 3 of 7 December 2026, C-22).")
    loopback = [mapping for mapping in mappings if mapping[1] == "127.0.0.1"]
    others = [mapping for mapping in mappings if mapping[1] != "127.0.0.1"]
    expected = 3 if compose.lan else 2
    if len(mappings) != expected:
        problems.append(f"{len(mappings)} mappings, where {expected} were expected.")
    if len(loopback) != 2:
        problems.append("HTTPS and plain HTTP are not both on 127.0.0.1.")
    if compose.lan:
        if len(others) != 1 or others[0][3] == http_port:
            problems.append("--lan expects one more mapping, the HTTPS port on the LAN address.")
    elif others:
        problems.append("a port is published beyond 127.0.0.1 without the LAN file.")
    if problems:
        raise Refused(" ".join(dict.fromkeys(problems)))
    log("The pre-start check passes: only the proxy publishes, only where expected, and deploy/.env is "
        "written as NAME=value.")


def ports(compose: Compose, *, environ: dict, log: Log) -> int:
    prestart(compose, environ=environ, log=log)
    return DONE


# --- The pause marker, and unpausing -----------------------------------------------------------------


def read_pause_marker(now) -> datetime.datetime | None:
    """When a backup that is still within its pause budget paused the server, or None."""
    try:
        started = datetime.datetime.fromisoformat(json.loads(PAUSE_MARKER.read_text(encoding="utf-8"))["paused_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return started if now() - started < PAUSE_MARKER_STALE_AFTER else None


def write_pause_marker(moment: datetime.datetime) -> None:
    PAUSE_MARKER.parent.mkdir(parents=True, exist_ok=True)
    PAUSE_MARKER.write_text(json.dumps({"paused_at": moment.isoformat(), "pid": os.getpid()}), encoding="utf-8")


def clear_pause_marker() -> None:
    with contextlib.suppress(FileNotFoundError):
        PAUSE_MARKER.unlink()


def leave_pause(compose: Compose, log: Log, now, *, who: str) -> bool:
    """Unpause a server a stopped backup left paused. False when a backup is running: nothing done."""
    if "server" not in compose.services("paused"):
        return True
    started = read_pause_marker(now)
    if started is not None:
        log(f"A backup paused the server at {started.isoformat(timespec='seconds')} and is taken to be "
            f"running; {who} leaves it paused. If no backup is running, delete {PAUSE_MARKER} and run "
            "'ops.py unpause'.")
        return False
    log(f"The server was paused, and no backup is running: {who} unpauses it.")
    compose("unpause", "server")
    clear_pause_marker()
    return True


def unpause(compose: Compose, *, log: Log, now=utc_now) -> int:
    if "server" not in compose.services("paused"):
        log("The server is not paused.")
        return DONE
    if not leave_pause(compose, log, now, who="ops.py unpause"):
        raise Refused("A backup is running.")
    return DONE


def up(compose: Compose, services: list[str], *, environ: dict, log: Log, now=utc_now) -> int:
    """The pre-start check, then ``up -d``, in this one process and environment (S-M1)."""
    prestart(compose, environ=environ, log=log)
    if not leave_pause(compose, log, now, who="ops.py up"):
        raise Refused("A backup is running; nothing was started.")
    compose("up", "-d", *services, timeout=LONG)
    log(f"Started: {', '.join(services) if services else 'the stack'}"
        f"{' with the LAN file' if compose.lan else ''}.")
    return DONE


# --- backup ------------------------------------------------------------------------------------------


@contextlib.contextmanager
def lock(folder: Path, log: Log, now=utc_now):
    """One backup at a time in a destination. A lock older than six hours is stale."""
    path = folder / LOCK_NAME
    if path.exists():
        age = now() - datetime.datetime.fromtimestamp(path.stat().st_mtime, datetime.timezone.utc)
        if age < LOCK_STALE_AFTER:
            raise Refused(f"{path} exists: another backup may be running. If none is, delete that file.")
        log(f"A lock {age} old was left by a run that stopped; it is removed.")
        path.unlink()
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(descriptor, f"{os.getpid()} {now().isoformat()}\n".encode())
        os.close(descriptor)
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()


def check_destination(destination: Path, environ: dict) -> Path:
    if not destination.is_absolute():
        raise Refused(f"The destination must be an absolute path: {destination}")
    checkout = inside_checkout(destination)
    if checkout is not None:
        raise Refused(f"{destination} is inside the git checkout {checkout}. A backup is never kept there.")
    for variable in ONEDRIVE_VARIABLES:
        root = environ.get(variable)
        if root and is_under_either(destination, Path(root)):
            raise Refused(f"{destination} is under OneDrive ({variable}). A backup stays unencrypted on this "
                          "machine only (Benjamin's ruling 4 of 7 December 2026, C-22).")
    return destination


def complete_sets(destination: Path) -> list[Path]:
    return sorted(
        path for path in destination.iterdir()
        if SET_NAME.fullmatch(path.name) and path.is_dir() and not is_link(path) and (path / MANIFEST).is_file()
    )


def apply_retention(destination: Path, keep: int, log: Log, *, written: str, now_name: str) -> None:
    sets = complete_sets(destination)
    for later in (path for path in sets if path.name > now_name):
        log(f"Warning: the set {later.name} is named later than now. It is not counted as the newest and is "
            "not deleted.")
    current = [path for path in sets if path.name <= now_name]
    kept = {path.name for path in current[-keep:]} | {written}
    for old in current:
        if old.name not in kept:
            shutil.rmtree(old)
            log(f"Deleted the older set {old.name} (the {keep} newest are kept).")


def remove_partials(destination: Path, log: Log) -> None:
    for path in destination.iterdir():
        if (path.name.endswith(PARTIAL_SUFFIX) and SET_NAME.fullmatch(path.name[: -len(PARTIAL_SUFFIX)])
                and path.is_dir() and not is_link(path)):
            shutil.rmtree(path)
            log(f"Deleted {path.name}, left incomplete by a run that stopped.")


@dataclass
class DumpListing:
    tables: int  # TABLE entries in the public schema
    table_data_entries: int


def read_back_dump(compose: Compose, dump: Path) -> DumpListing:
    """The dump's TABLE and TABLE DATA entries, after ``pg_restore`` has listed it and parsed it whole."""
    listing = compose("exec", "-T", "db", "sh", "-c", PG_RESTORE_LIST, stdin=dump, timeout=DUMP_TIMEOUT).text()
    compose("exec", "-T", "db", "sh", "-c", PG_RESTORE_PARSE, stdin=dump, timeout=DUMP_TIMEOUT)
    tables = sum(1 for schema, _ in TOC_TABLE.findall(listing) if schema == "public")
    return DumpListing(tables, sum(1 for line in listing.splitlines() if " TABLE DATA " in line))


def consistency_problems(fingerprint: dict, postgres_db: str, listing: DumpListing) -> list[str]:
    """Why the fingerprint does not describe the dump beside it (the security review's N1). A
    fingerprint taken through a one-off container follows Compose's interpolation; the dump, taken in
    the database container, does not."""
    problems = []
    if fingerprint.get("database") != postgres_db:
        problems.append(f"The fingerprint names the database {fingerprint.get('database')!r}; the database "
                        f"container names {postgres_db!r}.")
    if len(fingerprint.get("table_rows") or {}) != listing.tables:
        problems.append(f"The fingerprint counts {len(fingerprint.get('table_rows') or {})} table(s); the dump "
                        f"lists {listing.tables}.")
    return problems


def describe_files(folder: Path, names) -> dict:
    return {name: {"sha256": sha256(folder / name), "bytes": (folder / name).stat().st_size} for name in names}


def backup(compose: Compose, destination: Path, *, keep: int, log: Log, environ: dict, now=utc_now,
           commit=git_commit) -> int:
    # The fingerprint and the tars come from one-off server containers, which read deploy/.env.
    refuse_env_file()
    destination = check_destination(destination, environ)
    destination.mkdir(parents=True, exist_ok=True)
    with lock(destination, log, now):
        remove_partials(destination, log)
        if "server" in compose.services("paused") and not leave_pause(compose, log, now, who="ops.py backup"):
            raise Refused("Another backup holds the server paused.")
        running = compose.services("running")
        missing = [service for service in ("db", "server") if service not in running]
        if missing:
            raise Refused(f"Not running: {', '.join(missing)}. Start the stack first (docs/deployment.md).")
        pg_dump_version = compose("exec", "-T", "db", "pg_dump", "--version").text().strip()
        postgres_db = compose("exec", "-T", "db", "sh", "-c", POSTGRES_DB_NAME).text().strip()
        started = now()
        name = set_name(started)
        partial = destination / f"{name}{PARTIAL_SUFFIX}"
        if (destination / name).exists() or partial.exists():
            raise Refused(f"A set named {name} already exists.")
        partial.mkdir()
        try:
            return _copy_and_record(compose, destination, partial, name, started, postgres_db, pg_dump_version,
                                    keep=keep, log=log, now=now, commit=commit)
        except BaseException:
            # Nothing incomplete is left behind (the security review's N1).
            shutil.rmtree(partial, ignore_errors=True)
            raise


def _copy_and_record(compose: Compose, destination: Path, partial: Path, name: str, started, postgres_db: str,
                     pg_dump_version: str, *, keep: int, log: Log, now, commit) -> int:
    """The pause, the copy, the read-back and the manifest. ``backup`` deletes ``partial`` if this
    raises, so a failed backup leaves no set behind."""
    log(f"Backing up to {partial}; the server is paused for the copy.")
    write_pause_marker(started)
    compose("pause", "server")
    try:
        # --skip-checks: with the provider's keys set, the start-up check calls the provider, and
        # nothing calls it while the server is paused (the reviews of S3-4a, round 2).
        fingerprint = read_fingerprint(compose(
            "run", "--rm", "--no-deps", "-T", "server", "python", "manage.py", "deployment_fingerprint",
            "--skip-checks", timeout=FINGERPRINT_TIMEOUT))
        compose("exec", "-T", "db", "sh", "-c", PG_DUMP, stdout=partial / DUMP, timeout=DUMP_TIMEOUT)
        compose("run", "--rm", "--no-deps", "-T", "server", "tar", "-C", MEDIA_DIR, "-cf", "-", ".",
                stdout=partial / MEDIA_TAR, timeout=MEDIA_TAR_TIMEOUT, quiet_errors=True)
        compose("run", "--rm", "--no-deps", "-T", "server", "tar", "-C", LOGS_DIR, "-cf", "-", ".",
                stdout=partial / LOGS_TAR, timeout=LOGS_TAR_TIMEOUT, quiet_errors=True)
    finally:
        unpaused = compose("unpause", "server", check=False)
        clear_pause_marker()
        if unpaused.returncode != 0:
            log("THE SERVER IS STILL PAUSED. Unpause it: ops.py unpause (docs/deployment.md, 'Backups').")
    if unpaused.returncode != 0:
        raise Failed("The server could not be unpaused after the copy.")
    log(f"The server is unpaused, at most {(now() - started).total_seconds():.1f} s after the pause.")
    listing = read_back_dump(compose, partial / DUMP)
    problems = consistency_problems(fingerprint, postgres_db, listing)
    if problems:
        raise Failed(" ".join(problems) + " No set was kept.")
    try:
        tars = {tar_name: tar_check(partial / tar_name) for tar_name in (MEDIA_TAR, LOGS_TAR)}
    except UnsafeTar as problem:
        raise Failed(str(problem)) from None
    if fingerprint["media_files"]["missing"]:
        log(f"Warning: the database named {fingerprint['media_files']['missing']} file(s) missing from "
            "the media folder.")
    manifest = {
        "format": MANIFEST_FORMAT,
        "project": PROJECT,
        "name": name,
        "created_utc": started.astimezone(datetime.timezone.utc).isoformat(timespec="seconds"),
        "commit": commit(),
        "pg_dump_version": pg_dump_version,
        "postgres_db": postgres_db,
        "excluded_table_data": list(SIGNED_OUT_TABLES),
        "table_data_entries": listing.table_data_entries,
        "dump_tables": listing.tables,
        "fingerprint": fingerprint,
        "files": describe_files(partial, sorted(SET_FILES)),
        "tars": tars,
    }
    (partial / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    partial.rename(destination / name)
    log(f"Backup set {name}: {listing.table_data_entries} tables' data (none of "
        f"{', '.join(SIGNED_OUT_TABLES)}), {tars[MEDIA_TAR]['files']} uploaded file(s), "
        f"{tars[LOGS_TAR]['files']} log file(s); database.dump {manifest['files'][DUMP]['bytes']} bytes; "
        "read back whole, and the fingerprint names the dump's database and tables.")
    apply_retention(destination, keep, log, written=name, now_name=set_name(now()))
    return DONE


# --- verify and restore ------------------------------------------------------------------------------


def load_set(folder: Path) -> dict:
    """The set's manifest, once everything a restore checks before writing holds. Refuses otherwise."""
    path = folder / MANIFEST
    if not path.is_file():
        raise Refused(f"{folder} holds no {MANIFEST}: it is not a complete backup set.")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Refused(f"{path} is not JSON.") from None
    if not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_FORMAT or manifest.get("project") != PROJECT:
        raise Refused(f"{path} is not a {PROJECT} backup of format {MANIFEST_FORMAT}.")
    name = manifest.get("name")
    if not isinstance(name, str) or not SET_NAME.fullmatch(name) or name != folder.name:
        raise Refused(f"The manifest's name is not a set name equal to the folder's name ({folder.name}).")
    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != SET_FILES:
        raise Refused(f"The manifest must list exactly {', '.join(sorted(SET_FILES))}.")
    for file_name in sorted(SET_FILES):
        expected = files[file_name]
        if (not isinstance(expected, dict) or type(expected.get("bytes")) is not int
                or not isinstance(expected.get("sha256"), str)):
            raise Refused(f"The manifest's entry for {file_name} is not a size and a hash.")
    for file_name in sorted(SET_FILES):
        file_path = folder / file_name
        if not file_path.is_file():
            raise Refused(f"{file_name} is missing from the set.")
        expected = files[file_name]
        if file_path.stat().st_size != expected["bytes"] or sha256(file_path) != expected["sha256"]:
            raise Refused(f"{file_name} does not match the manifest's size and hash.")
    fingerprint = manifest.get("fingerprint")
    if not isinstance(fingerprint, dict) or not isinstance(fingerprint.get("table_rows"), dict):
        raise Refused("The manifest holds no fingerprint with its tables' row counts.")
    if not isinstance(manifest.get("postgres_db"), str) or fingerprint.get("database") != manifest["postgres_db"]:
        raise Refused("The manifest's fingerprint does not name the database the database container named "
                      "when the backup was taken.")
    tars = manifest.get("tars")
    for tar_name in (MEDIA_TAR, LOGS_TAR):
        try:
            summary = tar_check(folder / tar_name)
        except UnsafeTar as problem:
            raise Refused(str(problem)) from None
        if not isinstance(tars, dict) or summary != tars.get(tar_name):
            raise Refused(f"{tar_name}'s members differ from the manifest's counts.")
    return manifest


def dump_matches_manifest(compose: Compose, folder: Path, manifest: dict) -> DumpListing:
    """The dump listed and parsed whole, refused unless its TABLE and TABLE DATA entries are what the
    manifest and its fingerprint count (the security review's N1)."""
    listing = read_back_dump(compose, folder / DUMP)
    problems = consistency_problems(manifest["fingerprint"], manifest["postgres_db"], listing)
    if listing.table_data_entries != manifest.get("table_data_entries"):
        problems.append(f"pg_restore lists {listing.table_data_entries} tables' data; the manifest says "
                        f"{manifest.get('table_data_entries')}.")
    if problems:
        raise Refused(" ".join(problems) + " Nothing was written.")
    return listing


def verify(compose: Compose, folder: Path, *, log: Log) -> int:
    manifest = load_set(folder)
    listing = dump_matches_manifest(compose, folder, manifest)
    log(f"Set {manifest['name']} is whole: the manifest lists the three files and each matches its hash; "
        f"pg_restore lists the dump ({listing.tables} tables, {listing.table_data_entries} tables' data) and "
        "parses it to its end; the fingerprint names the database container's database and counts the "
        "dump's tables; and both tars hold only plain files and folders, the counts the manifest gives.")
    return DONE


def postgres_major(version) -> int:
    return int(version or 0) // 10000


def differences(source: dict, target: dict) -> list[str]:
    """Why ``target`` may not receive a backup whose fingerprint is ``source`` (D-131), and the code."""
    found = []
    if source["ai_provider"] != target["ai_provider"]:
        found.append(f"The backup's AI provider is {source['ai_provider']!r}; this server's is "
                     f"{target['ai_provider']!r}.")
    if source["embedding_model"] != target["embedding_model"]:
        found.append(f"The backup's embedding model is {source['embedding_model']!r}; this server's is "
                     f"{target['embedding_model']!r}.")
    for table, width in sorted(source["vector_columns"].items()):
        if width != target["embedding_dimension"]:
            found.append(f"The backup's {table}.embedding is {'vector' if width is None else f'vector({width})'}; "
                         f"this server embeds at {target['embedding_dimension']}.")
    for table, models in sorted(source["row_models"].items()):
        for model, rows in sorted(models.items()):
            if model != target["embedding_model"]:
                found.append(f"The backup holds {rows} {table} row(s) embedded by {model!r}, not by this "
                             f"server's {target['embedding_model']!r}.")
    return found


def compatibility(source: dict, target: dict) -> list[str]:
    """Why this server's code or PostgreSQL cannot take the backup; not a D-131 matter."""
    found = []
    lacking = sorted(set(source["migrations_applied"]) - set(target["migrations_available"]))
    if lacking:
        found.append(f"This server's code lacks {len(lacking)} migration(s) the backup has applied, "
                     f"among them {', '.join(lacking[:3])}.")
    if postgres_major(source["postgres_version"]) > postgres_major(target["postgres_version"]):
        found.append("This server's PostgreSQL is older than the backup's.")
    return found


def row_count_mismatches(manifest: dict, after: dict) -> list[str]:
    found = []
    for table, rows in sorted(manifest["fingerprint"]["table_rows"].items()):
        expected = 0 if table in SIGNED_OUT_TABLES else rows
        if after["table_rows"].get(table) != expected:
            found.append(f"{table}: {after['table_rows'].get(table)} row(s), where {expected} were expected.")
    return found


def media_mismatch(manifest: dict, after: dict) -> list[str]:
    before = manifest["fingerprint"]["media_files"]
    if after["media_files"] != before:
        return [f"the database names {after['media_files']['referenced']} stored file(s), "
                f"{after['media_files']['missing']} missing; the manifest says {before['referenced']} and "
                f"{before['missing']}."]
    return []


def server_states(compose: Compose) -> list[str]:
    return [state for state in SERVER_BUSY_STATES if "server" in compose.services(state)]


def restore(compose: Compose, folder: Path, *, check_only: bool, log: Log) -> int:
    # The target's fingerprint, after_restore and migrate run in one-off server containers, which
    # read deploy/.env.
    refuse_env_file()
    manifest = load_set(folder)
    source = manifest["fingerprint"]
    busy = server_states(compose)
    if busy:
        raise Refused(f"The server container is {busy[0]}. Stop it first: docker compose ... stop server "
                      "(docs/deployment.md). Nothing was written.")
    if "db" not in compose.services("running"):
        raise Refused("The database is not running. Start it alone first: ops.py up db. Nothing was written.")
    dump_matches_manifest(compose, folder, manifest)

    def one_off(*command, **options):
        return compose("run", "--rm", "--no-deps", "-T", "server", *command, **options)

    target = read_fingerprint(one_off("python", "manage.py", "deployment_fingerprint", timeout=FINGERPRINT_TIMEOUT))
    found = differences(source, target)
    other = compatibility(source, target)
    target_db = compose("exec", "-T", "db", "sh", "-c", POSTGRES_DB_NAME).text().strip()
    if target.get("database") != target_db:
        other.append(f"The target's fingerprint names the database {target.get('database')!r}, but pg_restore "
                     f"would write into the database container's {target_db!r}.")
    if target["table_rows"]:
        other.append(f"The target database is not empty: it holds {len(target['table_rows'])} table(s). "
                     "A backup is restored into a new, empty database only.")
    if one_off("find", MEDIA_DIR, "-mindepth", "1", "-print", "-quit").text().strip():
        other.append("The target's media folder is not empty.")
    restored_logs = f"{LOGS_DIR}/restored-{manifest['name']}"
    if one_off("find", LOGS_DIR, "-maxdepth", "1", "-name", f"restored-{manifest['name']}").text().strip():
        other.append(f"{restored_logs} already exists on the target.")
    if found:
        raise Refused(" ".join(found + other) + " " + D131)
    if other:
        raise Refused(" ".join(other) + " Nothing was written.")
    log(f"The target matches set {manifest['name']}: provider {target['ai_provider']!r}, embedding model "
        f"{target['embedding_model']!r} at {target['embedding_dimension']}, an empty database, media folder and "
        "no restored logs.")
    if check_only:
        return DONE

    with tempfile.TemporaryDirectory(prefix="callready-restore-") as temporary:
        copies = {tar_name: Path(temporary) / tar_name for tar_name in (MEDIA_TAR, LOGS_TAR)}
        try:
            for tar_name, copy in copies.items():
                write_checked_copy(folder / tar_name, copy)
        except UnsafeTar as problem:
            raise Refused(f"{problem} Nothing was written.") from None

        def step(written: str, *command, **options):
            try:
                return command[0](*command[1:], **options)
            except Failed as failure:
                raise Failed(f"{failure} {written} {DISCARD}") from None

        step("Its single transaction was rolled back: nothing was written.",
             compose, "exec", "-T", "db", "sh", "-c", PG_RESTORE, stdin=folder / DUMP, timeout=LONG)
        log("The database is restored.")
        loaded = "The database is loaded, holding no session or device token; the media and logs are not written."
        log(step(loaded, one_off, "python", "manage.py", "after_restore", "--confirm", "--skip-checks").text())
        step(loaded, one_off, "python", "manage.py", "check", "--tag", "embedding", "--fail-level", "WARNING")
        log("The embedding check passes: the restored database fits this server's provider (D-131).")
        after = read_fingerprint(step(loaded, one_off, "python", "manage.py", "deployment_fingerprint",
                                      timeout=FINGERPRINT_TIMEOUT))
        mismatches = row_count_mismatches(manifest, after)
        if mismatches:
            raise Failed(f"Restored, but the row counts are not the manifest's: {' '.join(mismatches)} {loaded} {DISCARD}")
        log(f"Every table holds the manifest's row count; {' and '.join(SIGNED_OUT_TABLES)} none.")
        step("The database is loaded; the media folder may hold part of the files; the logs are not written.",
             one_off, "tar", "-C", MEDIA_DIR, "-xf", "-", stdin=copies[MEDIA_TAR], timeout=LONG, quiet_errors=True)
        step(f"The database and the media are written; {restored_logs} may hold part of the logs.",
             one_off, "sh", "-c", LOGS_EXTRACT, "sh", restored_logs, stdin=copies[LOGS_TAR], timeout=LONG,
             quiet_errors=True)
        log(f"The uploaded files are restored, and the logs into {restored_logs}.")
        after = read_fingerprint(step("Everything is written.", one_off, "python", "manage.py",
                                      "deployment_fingerprint", timeout=FINGERPRINT_TIMEOUT))
        mismatch = media_mismatch(manifest, after)
        if mismatch:
            raise Failed(f"Restored, but {mismatch[0]} Everything is written. {DISCARD}")
        log(step("Everything is written; the migrations already applied stay applied.",
                 one_off, "python", "manage.py", "migrate", "--noinput", timeout=LONG).text())
    log(f"Restored set {manifest['name']}: every table holds the manifest's row count, no session or device "
        "token, and every stored file the manifest counts. Start the server: ops.py up (docs/deployment.md).")
    return DONE


# --- run ---------------------------------------------------------------------------------------------


def run_scheduled(compose: Compose, command: str, *, log: Log, now=utc_now) -> int:
    if command not in SCHEDULED_COMMANDS:
        raise Refused(f"ops.py runs only {', '.join(SCHEDULED_COMMANDS)}.")
    log(f"start {command}")
    if not leave_pause(compose, log, now, who=f"ops.py run {command}"):
        log("exit 1 (skipped; the next run tries again)")
        return FAILED
    result = compose("exec", "-T", "server", "python", "manage.py", command, check=False, timeout=LONG)
    output = (result.stdout + result.stderr).decode("utf-8", errors="replace").strip()
    if output:
        log(output)
    log(f"exit {result.returncode}")
    return DONE if result.returncode == 0 else FAILED


# --- The command line --------------------------------------------------------------------------------


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("keep at least one set")
    return number


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="ops.py", description=__doc__.split("\n\n")[0])
    commands = top.add_subparsers(dest="command", required=True)
    commands.add_parser("make-env", help="write deploy/.env from the example with new secrets")
    ports_parser = commands.add_parser("ports", help="the pre-start check: print the ports Compose would publish")
    ports_parser.add_argument("--lan", action="store_true", help="with compose.lan.yml")
    up_parser = commands.add_parser("up", help="the pre-start check, then start the stack")
    up_parser.add_argument("--lan", action="store_true", help="with compose.lan.yml")
    up_parser.add_argument("services", nargs="*", choices=SERVICES, metavar="SERVICE")
    commands.add_parser("unpause", help="unpause a server a stopped backup left paused")
    backup_parser = commands.add_parser("backup", help="back up the database, media and logs")
    backup_parser.add_argument("--destination", required=True, type=Path)
    backup_parser.add_argument("--keep", type=positive, default=DEFAULT_KEEP, metavar="N")
    backup_parser.add_argument("--log-dir", type=Path)
    verify_parser = commands.add_parser("verify", help="check one backup set")
    verify_parser.add_argument("--from", dest="folder", required=True, type=Path)
    restore_parser = commands.add_parser("restore", help="restore a set into an empty server")
    restore_parser.add_argument("--from", dest="folder", required=True, type=Path)
    restore_parser.add_argument("--check-only", action="store_true")
    run_parser = commands.add_parser("run", help="run one scheduled management command")
    run_parser.add_argument("name", choices=SCHEDULED_COMMANDS)
    run_parser.add_argument("--log-dir", type=Path)
    return top


def main(argv=None, *, runner: Runner | None = None, environ=None) -> int:
    arguments = parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        # A Windows console's code page cannot show every character a command may print.
        sys.stdout.reconfigure(errors="replace")
    environ = os.environ if environ is None else environ
    runner = runner or Runner()
    log_dir = getattr(arguments, "log_dir", None)
    log_name = {"backup": "backup.log", "run": f"{getattr(arguments, 'name', '')}.log"}.get(arguments.command)
    log = Log(log_dir / log_name if log_dir and log_name else None)
    try:
        if arguments.command == "make-env":
            return make_env(log=log)
        # Every other subcommand calls Docker: the session check comes first (the security review's N1).
        refuse_session_variables(environ)
        if arguments.command == "ports":
            return ports(Compose(runner, lan=arguments.lan), environ=environ, log=log)
        if arguments.command == "up":
            return up(Compose(runner, lan=arguments.lan), arguments.services, environ=environ, log=log)
        compose = Compose(runner)
        if arguments.command == "unpause":
            return unpause(compose, log=log)
        if arguments.command == "backup":
            return backup(compose, arguments.destination, keep=arguments.keep, log=log, environ=environ)
        if arguments.command == "verify":
            return verify(compose, arguments.folder, log=log)
        if arguments.command == "restore":
            return restore(compose, arguments.folder, check_only=arguments.check_only, log=log)
        return run_scheduled(compose, arguments.name, log=log)
    except Refused as refusal:
        log(f"REFUSED: {refusal}")
        return REFUSED
    except Failed as failure:
        log(f"FAILED: {failure}")
        return FAILED
    except Exception as error:  # noqa: BLE001 - a scheduled run under pythonw must leave a log line
        # The type alone, and a fixed sentence: an exception's own text could hold a path or a value.
        log(f"FAILED: an unexpected {type(error).__name__} stopped ops.py {arguments.command}. Nothing more is "
            "shown, because its message could hold a path or a value.")
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
