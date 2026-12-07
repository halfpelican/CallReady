"""The hosted configuration's files, read as text (CallReady S3-2a, CR-07; C-03, C-21).

``backend/Dockerfile``, ``backend/.dockerignore`` and the folder ``backend/deploy/``: the Compose
file, the Caddyfile, the environment example, the server's entrypoint and the README. These tests
need no Docker, so they run on CI; the stack itself was run and smoke-checked on Benjamin's machine
(C-21, "What S3-2a built and measured"). One test starts the installed Waitress in this process
with the Compose file's own flags, as ``apps/api/tests/test_request_body_bound.py`` starts one.

**How compose.yml is read.** The suite has no YAML library, and none is added for this. The file is
written in plain block style: two spaces an indent, no anchors, no inline comments, every flow
value on one line. ``mapping`` and ``sequence`` below read exactly that shape and fail on any line
they do not expect, so a reformat that would fool them fails loudly instead of passing.
"""

import ipaddress
import json
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path, PurePosixPath

import pytest
from django.conf import settings

from apps.applications.demo_data import default_data_directory
from apps.core.constants import MAX_REQUEST_BODY_BYTES

BACKEND = Path(settings.BASE_DIR)
REPOSITORY = BACKEND.parent
DEPLOY = BACKEND / "deploy"

COMPOSE = DEPLOY / "compose.yml"
CADDYFILE = DEPLOY / "Caddyfile"
ENV_EXAMPLE = DEPLOY / ".env.example"
ENTRYPOINT = DEPLOY / "server-entrypoint.sh"
README = DEPLOY / "README.md"
LAN_FILE = DEPLOY / "compose.lan.yml"
OPS = DEPLOY / "ops.py"
SCHEDULES = DEPLOY / "register_schedules.ps1"
DOCKERFILE = BACKEND / "Dockerfile"
DOCKERIGNORE = BACKEND / ".dockerignore"

# The development project and database (C-10), and the capstone's names.
NAMES_NOT_TO_USE = {"callready", "kmp", "backend"}
# Names of the secrets the environment example must leave empty.
SECRET_NAME = re.compile(r"SECRET|PASSWORD|TOKEN|(^|_)KEY$")
# Waitress closes an idle connection after channel_timeout, 120 s by default (C-21 finding 1).
WAITRESS_IDLE_SECONDS = 120
# The capabilities the database's entrypoint needs (compose.yml says why; checked at S3-2a).
DATABASE_CAPABILITIES = ["CHOWN", "DAC_READ_SEARCH", "SETGID", "SETUID"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# --- A reader for compose.yml's own shape -----------------------------------------------------------


def meaningful(lines):
    return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]


def depth(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def mapping(lines, indent):
    """``{key: (inline value, [lines under it])}`` for the keys at exactly ``indent`` spaces."""
    result = {}
    current = None
    for line in meaningful(lines):
        if depth(line) == indent:
            text = line.strip()
            assert not text.startswith("- "), f"a list item where a key was expected: {line!r}"
            key, separator, value = text.partition(":")
            assert separator and key, f"not a key: {line!r}"
            assert key not in result, f"key given twice: {key}"
            current = key
            result[key] = (value.strip(), [])
        elif depth(line) > indent and current is not None:
            result[current][1].append(line)
        else:
            raise AssertionError(f"a line outside its block: {line!r}")
    return result


def sequence(lines, indent):
    """The items of a block list at exactly ``indent`` spaces, each a one-line string."""
    items = []
    for line in meaningful(lines):
        assert depth(line) == indent and line.strip().startswith("- "), f"not a list item: {line!r}"
        items.append(unquote(line.strip()[2:]))
    return items


def compose():
    return mapping(read(COMPOSE).splitlines(), 0)


def services():
    return {name: mapping(lines, 4) for name, (_, lines) in mapping(compose()["services"][1], 2).items()}


def server_command():
    return sequence(services()["server"]["command"][1], 6)


def env_example():
    """``KEY=value`` lines of deploy/.env.example, in order."""
    values = {}
    for line in read(ENV_EXAMPLE).splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        assert separator, f"not KEY=value: {line!r}"
        assert key not in values, f"{key} given twice"
        values[key] = value
    return values


def caddyfile_without_comments() -> str:
    return "\n".join(line.split("#", 1)[0].rstrip() for line in read(CADDYFILE).splitlines())


# --- The project, the services and their ports --------------------------------------------------------


def test_the_reader_finds_the_three_services_and_nothing_else():
    assert set(compose()) == {"name", "services", "networks", "volumes"}
    assert set(services()) == {"db", "server", "proxy"}


def test_the_stack_has_a_project_name_of_its_own():
    name = compose()["name"][0]

    assert name == "callready-hosted"
    assert name.casefold() not in NAMES_NOT_TO_USE


def test_only_the_proxy_publishes_a_port_each_on_its_own_bind_address():
    """C-03: only the proxy's port is published, never Django's own and never the database's. HTTPS
    and the plain-HTTP redirect each have their own bind address, loopback when unset, so opening
    HTTPS to another interface does not open the redirect port with it."""
    stack = services()

    assert [name for name, keys in stack.items() if "ports" in keys] == ["proxy"]
    for name, keys in stack.items():
        assert "network_mode" not in keys, name
    assert sequence(stack["proxy"]["ports"][1], 6) == [
        "${CALLREADY_HTTPS_BIND_ADDRESS:-127.0.0.1}:${CALLREADY_HTTPS_PORT:-8443}:${CALLREADY_HTTPS_PORT:-8443}",
        "${CALLREADY_HTTP_BIND_ADDRESS:-127.0.0.1}:${CALLREADY_HTTP_PORT:-8080}:${CALLREADY_HTTP_PORT:-8080}",
    ]


def test_the_example_binds_both_ports_to_loopback_only():
    values = env_example()

    assert values["CALLREADY_HTTPS_BIND_ADDRESS"] == "127.0.0.1"
    assert values["CALLREADY_HTTP_BIND_ADDRESS"] == "127.0.0.1"
    assert "CALLREADY_BIND_ADDRESS" not in values


@pytest.mark.parametrize("path", [COMPOSE, CADDYFILE, ENV_EXAMPLE, ENTRYPOINT, README, DOCKERFILE, DOCKERIGNORE,
                                  LAN_FILE, OPS, SCHEDULES],
                         ids=lambda path: path.name)
def test_nothing_names_the_database_port(path):
    """The other checkout's database holds that port on this machine (C-10); nothing here names it."""
    assert "5432" not in read(path)


# --- The hosted flag and DEBUG, written into the server's environment -------------------------------------


def test_compose_writes_the_hosted_flag_on_and_debug_off_into_the_servers_environment():
    """``environment`` overrides ``env_file``, so a missing, empty or misspelt line in deploy/.env
    cannot turn the hosted check off or DEBUG on (the security review of S3-2a)."""
    server = services()["server"]
    environment = mapping(server["environment"][1], 6)

    assert sequence(server["env_file"][1], 6) == [".env"]
    assert environment["CALLREADY_HOSTED"][0] == '"True"'
    assert environment["DEBUG"][0] == '"False"'


def test_compose_never_passes_registration_open():
    """CallReady S3-3 (Benjamin's ruling 6 of 7 December 2026): compose.yml never passes
    REGISTRATION_OPEN, so the server's registration stays closed, its default, unless deploy/.env
    sets it. deploy/.env reaches the server through ``env_file``, and a value there that opens
    registration is refused at start-up by hosted.E007 (apps/core/tests/test_hosted_check.py)."""
    for name, keys in services().items():
        environment = mapping(keys["environment"][1], 6) if "environment" in keys else {}
        assert "REGISTRATION_OPEN" not in environment, name
    assert not any("REGISTRATION_OPEN" in line for line in meaningful(read(COMPOSE).splitlines()))


def test_neither_the_example_nor_the_readme_sets_registration_open():
    """Not as a value, and not as a line left commented out for someone to uncomment."""
    assert "REGISTRATION_OPEN" not in env_example()
    for path in (ENV_EXAMPLE, README):
        assert not re.search(r"^[#\s]*REGISTRATION_OPEN\s*=", read(path), re.MULTILINE), path.name
        assert "REGISTRATION_OPEN=" not in read(path), path.name


def test_compose_limits_the_servers_malloc_arenas_to_two():
    """CallReady S3-2b (C-12, "What S3-2b built"): with glibc's default, six syncs at the account
    limits in a row raised the next peak by 171 to 183 MB each; with two arenas the peak stopped
    rising, and with one Waitress thread it stopped too, so the growth is inferred to come from
    syncs running on different threads with arenas of their own. Written into the server's
    ``environment``, which every one-off command of the service shares."""
    environment = mapping(services()["server"]["environment"][1], 6)
    assert environment["MALLOC_ARENA_MAX"][0] == '"2"'


def test_neither_the_example_nor_the_readme_offers_the_flag_or_debug_as_a_dotenv_choice():
    values = env_example()

    assert "CALLREADY_HOSTED" not in values
    assert "DEBUG" not in values
    readme = read(README)
    assert "CALLREADY_HOSTED=" not in readme
    assert "DEBUG=" not in readme


# --- The database ---------------------------------------------------------------------------------------


def test_the_database_is_this_stacks_own():
    values = env_example()
    environment = mapping(services()["db"]["environment"][1], 6)

    assert values["CALLREADY_DB_NAME"].casefold() not in NAMES_NOT_TO_USE
    assert values["CALLREADY_DB_USER"].casefold() not in NAMES_NOT_TO_USE
    # From deploy/.env, never a literal such as the development database's kmp/kmp.
    assert environment["POSTGRES_DB"][0].startswith("${CALLREADY_DB_NAME:?")
    assert environment["POSTGRES_USER"][0].startswith("${CALLREADY_DB_USER:?")
    assert environment["POSTGRES_PASSWORD"][0].startswith("${CALLREADY_DB_PASSWORD:?")
    url = mapping(services()["server"]["environment"][1], 6)["DATABASE_URL"][0]
    assert url == "postgres://${CALLREADY_DB_USER}:${CALLREADY_DB_PASSWORD}@db/${CALLREADY_DB_NAME}"


# --- Privileges ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("service", "added"),
    [("server", []), ("proxy", ["NET_BIND_SERVICE"]), ("db", DATABASE_CAPABILITIES)],
)
def test_each_service_drops_every_capability_it_does_not_need(service, added):
    """The proxy keeps only the binding of ports below 1024 (a VM's 80 and 443); the database only
    what its entrypoint needs to own its data folder and drop to the postgres user; the server none.
    None of them gains privileges at exec (security finding 8 of S3-2a's review)."""
    keys = services()[service]

    assert sequence(keys["security_opt"][1], 6) == ["no-new-privileges:true"]
    assert sequence(keys["cap_drop"][1], 6) == ["ALL"]
    assert sequence(keys.get("cap_add", ("", []))[1], 6) == added
    assert "privileged" not in keys


# --- The server's command ---------------------------------------------------------------------------------


def test_the_server_command_is_exec_form_waitress_trusting_the_proxy_alone():
    """Benjamin's ruling 3 (C-21): Waitress trusts X-Forwarded-For and X-Forwarded-Proto from the
    proxy's fixed address, on a network that holds the proxy and the server alone."""
    stack = services()
    command = server_command()
    proxy_address = mapping(mapping(stack["proxy"]["networks"][1], 6)["edge"][1], 8)["ipv4_address"][0]
    edge = mapping(mapping(compose()["networks"][1], 2)["edge"][1], 4)
    subnet = sequence(mapping(edge["ipam"][1], 6)["config"][1], 8)

    assert command[0] == "waitress-serve"
    assert command[-1] == "config.wsgi:application"
    assert "--listen=0.0.0.0:8000" in command
    assert "--threads=24" in command
    assert f"--max-request-body-size={MAX_REQUEST_BODY_BYTES}" in command
    assert f"--trusted-proxy={proxy_address}" in command
    assert "--trusted-proxy-headers=x-forwarded-for x-forwarded-proto" in command
    assert not any("*" in argument for argument in command), "no wildcard proxy"
    assert not any("no-clear-untrusted-proxy-headers" in argument for argument in command)
    assert not any("trusted-proxy-count" in argument for argument in command)
    assert len(subnet) == 1 and subnet[0].startswith("subnet: ")
    assert ipaddress.ip_address(proxy_address) in ipaddress.ip_network(subnet[0].removeprefix("subnet: "))


def exchange(port, request):
    """Send raw bytes to a local server and read until it closes the connection."""
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.sendall(request)
        reply = b""
        while True:
            data = connection.recv(65536)
            if not data:
                break
            reply += data
        return reply


def serve_once_with_the_compose_flags(trusted_proxy=None):
    """Start the installed Waitress in this process with compose.yml's own command line, parsed by
    Waitress's own parser, on a free loopback port; send one request carrying forged forwarding
    headers from 127.0.0.1; return what the application saw. ``trusted_proxy`` replaces the
    compose file's address (172.16.84.10) when given, and nothing else is changed."""
    from waitress.adjustments import Adjustments
    from waitress.server import create_server

    options, arguments = Adjustments.parse_args(server_command()[1:])
    assert arguments == ["config.wsgi:application"]
    for key in ("help", "call", "listen"):
        options.pop(key, None)
    if trusted_proxy is not None:
        options["trusted_proxy"] = trusted_proxy
    seen = {}

    def application(environ, start_response):
        for name in ("REMOTE_ADDR", "wsgi.url_scheme", "HTTP_X_FORWARDED_FOR", "HTTP_X_FORWARDED_PROTO",
                     "HTTP_FORWARDED"):
            seen[name] = environ.get(name)
        start_response("200 OK", [("Content-Length", "0")])
        return [b""]

    server = create_server(application, host="127.0.0.1", port=0, **options)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        reply = exchange(
            server.effective_port,
            b"GET / HTTP/1.1\r\nHost: callready.localhost\r\nConnection: close\r\n"
            b"X-Forwarded-For: 203.0.113.99, 198.51.100.7\r\nX-Forwarded-Proto: https\r\n"
            b"Forwarded: for=192.0.2.44;proto=https\r\n\r\n",
        )
    finally:
        # Closed from inside the loop's own thread (S3-2c). Waitress's trigger wakes the loop and runs
        # the callback in that thread once its select() has returned (waitress/trigger.py); the close
        # takes the listening socket and the trigger out of the loop's map, and run() returns when
        # the map is empty. server.close() called from this thread closed the sockets the loop could
        # be inside select() on, and Windows then raised OSError [WinError 10038] in the server
        # thread, which pytest reported as PytestUnhandledThreadExceptionWarning.
        server.trigger.pull_trigger(server.close)
        thread.join(timeout=10)
    assert not thread.is_alive(), "the server's loop did not end"
    assert reply.startswith(b"HTTP/1.1 200 "), reply
    return seen


def test_waitress_takes_the_address_and_scheme_from_the_trusted_peer_alone():
    """Ruling 3's mechanism, from the installed Waitress with compose.yml's exact flags. From the
    trusted peer, X-Forwarded-For sets REMOTE_ADDR to its last entry and X-Forwarded-Proto sets the
    scheme; Forwarded is not among the trusted headers and is removed."""
    seen = serve_once_with_the_compose_flags(trusted_proxy="127.0.0.1")

    assert seen["REMOTE_ADDR"] == "198.51.100.7"
    assert seen["wsgi.url_scheme"] == "https"
    assert seen["HTTP_FORWARDED"] is None


def test_waitress_removes_forwarding_headers_from_any_other_peer():
    """The same flags, the compose file's own proxy address, and a request from 127.0.0.1, which is
    not that address: the forged headers are removed and REMOTE_ADDR stays the peer's."""
    seen = serve_once_with_the_compose_flags()

    assert seen["REMOTE_ADDR"] == "127.0.0.1"
    assert seen["wsgi.url_scheme"] == "http"
    assert seen["HTTP_X_FORWARDED_FOR"] is None
    assert seen["HTTP_X_FORWARDED_PROTO"] is None
    assert seen["HTTP_FORWARDED"] is None


def test_the_server_stops_on_sigint_and_runs_as_one_service():
    server = services()["server"]

    assert server["stop_signal"][0] == "SIGINT"
    # One Waitress process: the counters are per process (C-13: rate-limit counters live in each
    # process's own memory).
    assert "deploy" not in server and "scale" not in server


def test_the_proxy_network_holds_the_proxy_and_the_server_alone():
    stack = services()
    networks = mapping(compose()["networks"][1], 2)

    assert set(mapping(stack["proxy"]["networks"][1], 6)) == {"edge"}
    assert set(mapping(stack["server"]["networks"][1], 6)) == {"edge", "data"}
    assert set(mapping(stack["db"]["networks"][1], 6)) == {"data"}
    assert mapping(networks["data"][1], 4)["internal"][0] == "true"


def test_the_entrypoint_runs_the_checks_before_waitress_by_name_or_path():
    """The entrypoint's check is the readable first stop; config/wsgi.py's is the one every WSGI
    server meets (apps/core/tests/test_hosted_check.py)."""
    script = read(ENTRYPOINT)
    lines = [line.strip() for line in script.splitlines()]

    assert "\r" not in script
    assert script.startswith("#!/bin/sh\n")
    assert "set -eu" in lines
    assert "waitress-serve | */waitress-serve)" in lines
    assert lines.index("python manage.py check") < lines.index('exec "$@"')


def test_the_dockerfile_is_exec_form_non_root_and_pinned():
    text = read(DOCKERFILE)
    instructions = [line for line in text.splitlines() if line and not line.startswith(("#", " "))]
    entrypoint = next(line for line in instructions if line.startswith("ENTRYPOINT "))
    command = next(line for line in instructions if line.startswith("CMD "))

    assert json.loads(entrypoint.removeprefix("ENTRYPOINT ")) == ["/app/backend/deploy/server-entrypoint.sh"]
    assert isinstance(json.loads(command.removeprefix("CMD ")), list)
    users = [line for line in instructions if line.startswith("USER ")]
    assert users == ["USER callready"]
    assert instructions.index(users[0]) < instructions.index(entrypoint)
    assert not any(line.startswith("EXPOSE") for line in instructions)
    assert not any(re.match(r"COPY\s+\.\s", line) for line in instructions), "no copy of the whole context"
    for line in instructions:
        if line.startswith("FROM "):
            assert re.search(r":\d+\.\d+\.\d+-", line), f"not pinned to a version: {line}"


def test_every_image_in_the_stack_is_pinned_to_a_version():
    for name, keys in services().items():
        if "image" in keys and "build" not in keys:
            assert re.search(r":\d+\.\d+\.\d+-", keys["image"][0]), f"{name}: {keys['image'][0]}"


def test_the_build_context_lets_in_exactly_the_listed_paths():
    lines = meaningful(read(DOCKERIGNORE).splitlines())

    assert lines[0] == "*"
    let_in = {line[1:] for line in lines if line.startswith("!")}
    assert let_in == {"manage.py", "requirements.txt", "config", "apps", "frontend",
                      "deploy/server-entrypoint.sh", "scripts/measurement_record.py"}
    last_let_in = max(index for index, line in enumerate(lines) if line.startswith("!"))
    left_out_after = set(lines[last_let_in + 1:])
    assert {"**/.env", "**/.env.*", "apps/**/tests", "frontend/node_modules"} <= left_out_after


def test_scripts_measurement_record_is_the_one_scripts_file_in_the_image_because_three_commands_import_it():
    """Of scripts/, only measurement_record.py reaches the image: classify_documents,
    summarise_documents and summarise_meetings import it at module level (C-10's guard), and S3-2a
    showed the three fail to import without it. A new import of anything else in scripts/ fails here
    first."""
    importers = {}
    for path in sorted((BACKEND / "apps").rglob("*.py")):
        if "tests" in path.parts:
            continue
        for module in re.findall(r"^\s*(?:from|import)\s+(scripts(?:\.\w+)*)", read(path), re.MULTILINE):
            importers.setdefault(module, set()).add(path.stem)

    assert importers == {
        "scripts.measurement_record": {"classify_documents", "summarise_documents", "summarise_meetings"},
    }
    copies = [line for line in read(DOCKERFILE).splitlines() if line.startswith("COPY scripts")]
    assert copies == ["COPY scripts/measurement_record.py scripts/measurement_record.py"]


# --- Volumes and logs ------------------------------------------------------------------------------------


def test_each_service_rotates_its_container_log():
    for name, keys in services().items():
        logging = mapping(keys["logging"][1], 6)
        options = mapping(logging["options"][1], 8)
        assert logging["driver"][0] == "json-file", name
        assert unquote(options["max-size"][0]) and unquote(options["max-file"][0]), name


def test_every_volume_is_a_named_volume_of_this_project():
    """None in the working tree; the one bind mount is the Caddyfile, read-only."""
    declared = set(mapping(compose()["volumes"][1], 2))
    for name, keys in services().items():
        for entry in sequence(keys.get("volumes", ("", []))[1], 6):
            source, target, *mode = entry.split(":")
            if source == "./Caddyfile":
                assert name == "proxy" and target == "/etc/caddy/Caddyfile" and mode == ["ro"]
            else:
                assert source in declared, f"{name}: {entry}"
    assert declared == {"pgdata", "caddy_data", "caddy_config", "media", "logs", "outbox"}


def test_the_servers_paths_are_its_volumes():
    server = services()["server"]
    environment = mapping(server["environment"][1], 6)
    mounts = {entry.split(":")[1] for entry in sequence(server["volumes"][1], 6)}

    assert environment["MEDIA_ROOT"][0] in mounts
    assert environment["EMAIL_FILE_PATH"][0] in mounts
    for name in ("AUDIT_LOG_PATH", "ERROR_LOG_PATH", "WAITRESS_LOG_PATH", "ATTEMPTS_LOG_PATH"):
        assert str(PurePosixPath(environment[name][0]).parent) in mounts, name


# --- The Caddyfile ---------------------------------------------------------------------------------------


def test_the_caddyfile_has_one_site_and_no_plain_http_site():
    """The global block and one site block, the HTTPS site address from deploy/.env. With no
    http:// site, Caddy's plain-HTTP port can only redirect to HTTPS."""
    text = caddyfile_without_comments()
    blocks = [line for line in text.splitlines() if line and not line[0].isspace()]

    assert blocks == ["{", "}", "{$CALLREADY_SITE_ADDRESS} {", "}"]
    assert "http://" not in text


def test_the_caddyfile_caps_the_body_at_waitress_ceiling():
    """52MiB is exactly 54,525,952 bytes; 52MB would be 52,000,000 (C-21 finding 1)."""
    text = caddyfile_without_comments()

    assert MAX_REQUEST_BODY_BYTES == 52 * 1024 * 1024
    assert re.search(r"^\s+max_size 52MiB$", text, re.MULTILINE)


def test_the_caddyfile_trusts_nothing_logs_nothing_and_sends_no_hsts():
    text = caddyfile_without_comments()

    assert "log_credentials" not in text
    assert "trusted_proxies" not in text
    assert not re.search(r"^\s*log\b", text, re.MULTILINE), "no access log"
    assert "strict-transport-security" not in text.lower()
    assert re.search(r"^\s+skip_install_trust$", text, re.MULTILINE)
    assert re.search(r"^\s+reverse_proxy server:8000 \{$", text, re.MULTILINE)


def test_the_caddyfile_keeps_upstream_connections_shorter_than_waitress_does():
    keepalive = re.search(r"^\s+keepalive (\d+)s$", caddyfile_without_comments(), re.MULTILINE)

    assert keepalive is not None
    assert int(keepalive.group(1)) < WAITRESS_IDLE_SECONDS


# --- The environment example -----------------------------------------------------------------------------


def test_the_env_example_holds_no_secret():
    values = env_example()
    secrets = {key for key in values if SECRET_NAME.search(key)}

    assert secrets >= {"SECRET_KEY", "CALLREADY_DB_PASSWORD", "ANTHROPIC_API_KEY", "VOYAGE_API_KEY"}
    assert {key: values[key] for key in secrets if values[key]} == {}


def test_the_env_example_is_a_safe_hosted_configuration():
    values = env_example()
    site = values["CALLREADY_SITE_ADDRESS"]
    name, _, port = site.rpartition(":")

    assert values["SESSION_COOKIE_SECURE"] == "True"
    assert values["CSRF_COOKIE_SECURE"] == "True"
    assert values["SECURE_HSTS_SECONDS"] == "0"
    assert values["AI_PROVIDER"] == "anthropic"
    # The proxy's site, Django's hosts and the reset links name one address.
    assert name == "callready.localhost" and port == values["CALLREADY_HTTPS_PORT"]
    assert values["ALLOWED_HOSTS"] == name
    assert values["PUBLIC_BASE_URL"] == f"https://{site}"
    assert values["CALLREADY_CADDY_LOCAL_CERTS"] == "local_certs"
    # The home-network way is off until S4-2 can test it (Benjamin's ruling 2 of 7 December 2026, C-22).
    assert values["CALLREADY_LAN_ADDRESS"] == ""
    assert values["CALLREADY_CADDY_DEFAULT_SNI"] == ""


# --- The home-network files (CallReady S3-4a) ------------------------------------------------------------


def lan_services():
    top = mapping(read(LAN_FILE).splitlines(), 0)
    assert set(top) == {"services"}
    return {name: mapping(lines, 4) for name, (_, lines) in mapping(top["services"][1], 2).items()}


def test_the_lan_file_adds_https_on_the_lan_address_and_nothing_else():
    """Compose concatenates the ports of several -f files (C-22, A1), so this file adds one mapping
    beside the base file's two loopback ones. It names the HTTPS port only: the plain-HTTP port
    stays on 127.0.0.1 always, and nothing is published on every interface (Benjamin's ruling 3 of
    7 December 2026, C-22). It refuses to load while the address is empty."""
    services_of_the_lan_file = lan_services()

    assert set(services_of_the_lan_file) == {"proxy"}
    assert set(services_of_the_lan_file["proxy"]) == {"ports"}
    assert sequence(services_of_the_lan_file["proxy"]["ports"][1], 6) == [
        "${CALLREADY_LAN_ADDRESS:?set CALLREADY_LAN_ADDRESS in deploy/.env}:${CALLREADY_HTTPS_PORT:-8443}"
        ":${CALLREADY_HTTPS_PORT:-8443}",
    ]
    assert "CALLREADY_HTTP_PORT" not in read(LAN_FILE).replace("CALLREADY_HTTPS_PORT", "")


def test_the_caddyfile_takes_default_sni_from_the_environment_in_its_global_block():
    """One IP-addressed way at a time, the one default_sni names (C-22, C1). Empty by default."""
    text = caddyfile_without_comments()
    # The global block ends at the first line that is a lone closing brace.
    global_block = re.split(r"^\}$", text, maxsplit=1, flags=re.MULTILINE)[0]
    environment = mapping(services()["proxy"]["environment"][1], 6)

    assert re.search(r"^\s+\{\$CALLREADY_CADDY_DEFAULT_SNI\}$", global_block, re.MULTILINE)
    assert environment["CALLREADY_CADDY_DEFAULT_SNI"][0] == "${CALLREADY_CADDY_DEFAULT_SNI:-}"


def test_the_operations_files_are_not_in_the_image():
    """ops.py, the schedule script and the LAN file run on the host. The build context lets in only
    the paths test_the_build_context_lets_in_exactly_the_listed_paths lists, none of them these."""
    let_in = {line[1:] for line in meaningful(read(DOCKERIGNORE).splitlines()) if line.startswith("!")}
    for path in (OPS, SCHEDULES, LAN_FILE):
        assert f"deploy/{path.name}" not in let_in and "deploy" not in let_in


# --- What git ignores ------------------------------------------------------------------------------------


def git_ignores(relative: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(REPOSITORY), "check-ignore", "-q", "--no-index", relative],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode in (0, 1), result.stderr
    return result.returncode == 0


needs_git = pytest.mark.skipif(shutil.which("git") is None or not (REPOSITORY / ".git").exists(),
                               reason="needs git and a checkout")


@needs_git
def test_the_env_file_and_any_certificate_or_key_under_deploy_are_ignored():
    """The authority's key and certificates are never committed (Benjamin's ruling 2), nor deploy/.env."""
    for name in (".env", "root.crt", "intermediate.crt", "root.pem", "root.key", "server.cer", "bundle.p12"):
        assert git_ignores(f"backend/deploy/{name}"), name
    for name in (".env.example", "compose.yml", "Caddyfile", "README.md", "server-entrypoint.sh",
                 "compose.lan.yml", "ops.py", "register_schedules.ps1"):
        assert not git_ignores(f"backend/deploy/{name}"), name


CERTIFICATE_EXTENSIONS = (".crt", ".pem", ".key", ".cer", ".der", ".p12", ".pfx", ".csr")


@needs_git
def test_crt_pem_key_cer_der_p12_pfx_and_csr_files_are_ignored_anywhere_in_the_repository():
    """The root .gitignore holds the ruling for the whole repository, not only backend/deploy/: a
    file ending in any of the eight extensions above is ignored, wherever it is. One path or more
    for each extension; other extensions are not checked."""
    paths = (
        "android/app/src/debug/res/raw/caddy_root.crt", "backend/root.crt", "docs/callready-local-root.crt",
        "backend/apps/core/server.pem", "root.key", "backend/server.cer",
        "android/app/src/debug/res/raw/local_root.der", "docs/client.p12", "android/root.pfx",
        "backend/request.csr",
    )
    assert {Path(path).suffix for path in paths} == set(CERTIFICATE_EXTENSIONS)
    for path in paths:
        assert git_ignores(path), path


# --- The README and the demo set --------------------------------------------------------------------------


def test_readme_docker_lines_use_dc_except_four_listing_commands():
    """``-p`` makes the project name independent of any .env file or session variable; at S3-2a a
    session COMPOSE_PROJECT_NAME named the project when -p was left out (C-21, "What S3-2a built
    and measured"). The README's $dc passes -p, the project directory and the file, and every line
    of it that starts with ``docker`` goes through $dc, except four read-only listings
    (``docker ps``, ``docker volume ls``, ``docker image ls``, ``docker network ls``). Lines that do
    not start with ``docker`` are not checked."""
    text = read(README)

    assert "'-p', 'callready-hosted'" in text
    assert "'--project-directory', 'backend\\deploy'" in text
    assert "'-f', 'backend\\deploy\\compose.yml'" in text
    commands = [line.strip() for line in text.splitlines() if line.strip().startswith("docker ")]
    assert commands, "the README documents no docker command"
    for command in commands:
        assert command.startswith(("docker @dc ", "docker ps", "docker volume ls", "docker image ls",
                                   "docker network ls")), command


def test_the_demo_mount_is_where_the_loader_looks_inside_the_image():
    """The loader reads BASE_DIR's parent's demo-data/ and takes no folder option (S2-6). In the
    image BASE_DIR is the WORKDIR, so the README's one-off command mounts the repository's
    demo-data/ read-only beside it."""
    # The final stage's WORKDIR, the last one in the file; the first is the front-end build's.
    workdir = re.findall(r"^WORKDIR (\S+)$", read(DOCKERFILE), re.MULTILINE)[-1]
    expected = PurePosixPath(workdir).parent / "demo-data"

    assert workdir == "/app/backend"
    assert default_data_directory() == BACKEND.parent / "demo-data"
    assert f":{expected}:ro" in read(README)
