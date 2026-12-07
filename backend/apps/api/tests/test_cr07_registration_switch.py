"""CallReady S3-3 (CR-07, C-06): the registration switch, ``REGISTRATION_OPEN``.

Benjamin's rulings of 7 December 2026, numbered as C-06's "Addition, S3-3" numbers them
(``docs/decisions/2026-11-29-C-06-registration-closed.md`` at the repository root):

1. **Unset means closed.** ``config/settings.py`` reads ``REGISTRATION_OPEN`` from the process
   environment. A value holding any character outside ASCII is off. Otherwise, with space, tab,
   CR, LF, VT and FF removed from its ends and nothing else, it is on only when it is one of six
   spellings in any letter case: ``true``, ``on``, ``ok``, ``y``, ``yes`` and ``1``. Unset, empty,
   any other spelling, any other number and anything unreadable leave it off. The tests below pin
   each spelling both ways.
2. **Closed, ``POST /api/auth/register`` answers 403** with ``{"detail": REGISTRATION_CLOSED_MESSAGE,
   "code": "registration_closed"}``, before the body is read, so the reply is the same whatever the
   body and whoever asks, and it creates no user, login record, session, device token or email. The
   route stays ``AllowAny`` and in the ``auth`` rate scope, so the 429 still comes first. Its other
   methods answer as they did.
3. **A hosted instance cannot open it** (C-06's words): with ``CALLREADY_HOSTED`` on, the start-up
   check refuses it, ``hosted.E007`` (``apps/core/tests/test_hosted_check.py``), wherever that check
   runs. C-21's S3-5 item 8 records two deliberate ways to serve without the check.
4. **S3-3 is server-only:** nothing under ``backend/frontend/`` changes. Nothing here tests that.
5. **The suite opens it with a fixture** (``conftest.py``'s ``registration_open``), so FR-01's tests
   stay as they are. The view reads the setting per request, so a test closes it with
   ``settings.REGISTRATION_OPEN = False``. Because the fixture opens it for every test, the default
   is proved here without the fixture: ``config/settings.py`` executed afresh with the variable
   unset, and in a new Python process.
6. **``deploy/compose.yml`` never passes ``REGISTRATION_OPEN``:** tested in
   ``apps/core/tests/test_hosted_deployment_files.py``, not here.
7. **``GET /api/auth/lockout-policy`` gains ``registration_open``,** a JSON boolean read from the
   same setting per request, so the web app can learn before any attempt that registration is
   closed.

**The S3-2c faults on the closed route.** A body nested too deeply to decode, a lone surrogate and
a NUL in a JSON string, a NUL in a query parameter, and a ``Content-Type`` that cannot be read each
answer no 500 with registration closed: the first four get the closed 403, because the body and the
query are never read, and the last gets ``config/wsgi.py``'s 400, which comes before Django.

**Where ``backend/.env`` stands.** ``config/settings.py`` reads ``backend/.env`` if it exists, and
django-environ copies each of its values into ``os.environ`` unless the variable is already set. The
tests that execute the settings afresh replace ``environ.Env.read_env`` with a function that reads
nothing, as ``test_production_settings.py`` does, and remove ``REGISTRATION_OPEN`` from the
environment first, including any value the suite's own start-up copied in from that file. The new
process's environment is built the same way. No test here reads the file.
"""

import importlib.util
import json
import os
import subprocess
import sys
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import environ
import pytest
from django.conf import settings as live_settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import LoginAttempt
from apps.applications.models import DeviceToken
from apps.core.constants import (
    AUTHENTICATION_THROTTLE_RATE,
    REGISTRATION_CLOSED_CODE,
    REGISTRATION_CLOSED_MESSAGE,
)
# Imported here, as test_nul_in_requests.py imports it, so the module is loaded once at collection.
from config.wsgi import CHARSET_NOT_UTF8_MESSAGE
from config.wsgi import application as served_application
from conftest import PASSWORD

User = get_user_model()

pytestmark = pytest.mark.django_db

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
POLICY = "/api/auth/lockout-policy"
BACKEND = Path(live_settings.BASE_DIR)
SETTINGS_FILE = BACKEND / "config" / "settings.py"

CLOSED = {"detail": REGISTRATION_CLOSED_MESSAGE, "code": REGISTRATION_CLOSED_CODE}
VALID = {"name": "Nadia Newcomer", "email": "nadia.newcomer@example.com", "password": PASSWORD}
POLICY_KEYS = {"lockout_threshold", "lockout_duration_seconds", "registration_open"}
NEVER_CACHE_DIRECTIVES = {"max-age=0", "no-cache", "no-store", "must-revalidate", "private"}
AUTH_LIMIT = ScopedRateThrottle().parse_rate(AUTHENTICATION_THROTTLE_RATE)[0]
CALLERS = ("anonymous", "employee", "administrator")


@pytest.fixture
def closed(settings):
    """Registration closed for this test, over conftest.py's ``registration_open``."""
    settings.REGISTRATION_OPEN = False


def client_for(request, caller, **kwargs):
    client = APIClient(**kwargs)
    if caller != "anonymous":
        client.force_login(request.getfixturevalue(caller))
    return client


def send(client, body, content_type="application/json", path=REGISTER):
    return client.generic("POST", path, data=body, content_type=content_type)


def assert_closed(response):
    assert response.status_code == 403, (response.status_code, response.content)
    assert response.json() == CLOSED


def error_log_text(error_log_file):
    return error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""


# --- 1. How the setting is read --------------------------------------------------------------------


def load_settings(monkeypatch, value=None, **environment):
    """``config/settings.py`` executed as a new module: ``.env`` not read, ``REGISTRATION_OPEN``
    removed from the environment and then set to ``value`` unless it is None. Nothing here touches
    the live settings."""
    monkeypatch.delenv("REGISTRATION_OPEN", raising=False)
    monkeypatch.setenv("SECRET_KEY", "settings-under-test")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:password@127.0.0.1:5432/no_such_database")
    if value is not None:
        monkeypatch.setenv("REGISTRATION_OPEN", value)
    for name, setting in environment.items():
        monkeypatch.setenv(name, setting)
    monkeypatch.setattr(environ.Env, "read_env", staticmethod(lambda *args, **kwargs: None))
    spec = importlib.util.spec_from_file_location("registration_settings_under_test", SETTINGS_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Every spelling that opens registration, in the cases a person writes, and padded with each of the
# six characters that count as padding: space, tab, CR, LF, VT and FF.
OPENING_VALUES = ["true", "True", "TRUE", "on", "On", "ON", "ok", "OK", "Ok", "y", "Y", "yes", "Yes",
                  "YES", "1", " true ", "\tyes\t", "True\n", "\r\non\r\n", "\x0bok\x0c"]
# What leaves it closed: empty and blank; the false spellings; numbers other than 1, which
# django-environ's env.bool would read as true; digits from other scripts, which int() reads as 1; a
# letter outside ASCII that lower-cases to an ASCII one (KELVIN SIGN, so "OK" spelt with it); quotes
# kept in the value; near misses; and a "$NAME" proxy, which env.bool would follow to another
# variable (DEBUG is set to "True" for that case below). Then white space that is not padding:
# non-ASCII white space (NO-BREAK SPACE, IDEOGRAPHIC SPACE, NEXT LINE, LINE SEPARATOR), which
# str.strip() would remove, and the ASCII separators 0x1C to 0x1F, which str.strip() also removes
# (security-reviewer's probe of 7 December 2026 found the first five of these opening it).
CLOSING_VALUES = ["", " ", "\t", "false", "False", "FALSE", "off", "Off", "no", "No", "n", "N", "0",
                  "00", "2", "-1", "10", "1.0", "1_0", "+1", "١", "１", "OK", '"true"',
                  "'yes'", "tru", "truee", "yes please", "true;", "enable", "open", "maybe", "none",
                  "null", "$DEBUG",
                  "\xa0true\xa0", "　yes", "\x1ctrue\x1f", "\x85on", "y ", "\x1dyes\x1e"]


def test_unset_leaves_registration_closed(monkeypatch):
    loaded = load_settings(monkeypatch)

    assert loaded.REGISTRATION_OPEN is False


@pytest.mark.parametrize("value", OPENING_VALUES, ids=repr)
def test_a_recognised_true_spelling_opens_registration(monkeypatch, value):
    loaded = load_settings(monkeypatch, value)

    assert loaded.REGISTRATION_OPEN is True


@pytest.mark.parametrize("value", CLOSING_VALUES, ids=repr)
def test_any_other_value_leaves_registration_closed(monkeypatch, value):
    loaded = load_settings(monkeypatch, value, DEBUG="True")

    assert loaded.REGISTRATION_OPEN is False


def test_the_setting_is_a_real_boolean_either_way(monkeypatch):
    assert type(load_settings(monkeypatch, "yes").REGISTRATION_OPEN) is bool
    assert type(load_settings(monkeypatch, "junk").REGISTRATION_OPEN) is bool


CHILD = (
    "import environ\n"
    "environ.Env.read_env = staticmethod(lambda *args, **kwargs: None)\n"
    "import config.settings\n"
    "print(repr(config.settings.REGISTRATION_OPEN))\n"
)


def settings_in_a_new_process(tmp_path, **environment):
    """``REGISTRATION_OPEN`` as ``config.settings`` sets it in a new Python process started from
    ``backend/``, which never reads ``backend/.env`` and inherits no ``REGISTRATION_OPEN``. The
    child prints that one value and nothing else."""
    child_environment = {name: value for name, value in os.environ.items() if name != "REGISTRATION_OPEN"}
    child_environment.update(
        SECRET_KEY="settings-under-test",
        DATABASE_URL="postgres://user:password@127.0.0.1:5432/no_such_database",
        AUDIT_LOG_PATH=str(tmp_path / "audit.log"),
        ERROR_LOG_PATH=str(tmp_path / "errors.log"),
        WAITRESS_LOG_PATH=str(tmp_path / "waitress.log"),
        ATTEMPTS_LOG_PATH=str(tmp_path / "attempts.log"),
    )
    child_environment.update(environment)
    result = subprocess.run([sys.executable, "-c", CHILD], cwd=BACKEND, env=child_environment,
                            capture_output=True, text=True, timeout=120, check=False)
    assert result.returncode == 0, result.stderr[-2000:]
    return result.stdout.strip()


def test_in_a_new_process_with_the_variable_absent_registration_is_closed(tmp_path):
    assert settings_in_a_new_process(tmp_path) == "False"


def test_in_a_new_process_the_variable_is_seen_when_it_is_set(tmp_path):
    """The other half of the test above: the same child, given the variable, reports it, so the
    closed answer there is the default and not a child that cannot see its environment."""
    assert settings_in_a_new_process(tmp_path, REGISTRATION_OPEN="True") == "True"


def test_the_suite_opens_registration_with_its_fixture(request, monkeypatch):
    """What this proves, and no more: conftest.py's autouse ``registration_open`` is active in this
    test, the live setting is on, and ``config/settings.py`` itself, executed afresh with the
    variable unset, leaves it off. So with no ``REGISTRATION_OPEN`` in the environment the fixture is
    what opens it, which is the case in CI. On a machine whose environment or ``backend/.env`` also
    opens it, the live setting would be on either way, and this test cannot tell the two apart."""
    assert "registration_open" in request.fixturenames
    assert live_settings.REGISTRATION_OPEN is True
    assert load_settings(monkeypatch).REGISTRATION_OPEN is False


# --- 2. The closed route ------------------------------------------------------------------------------


# Every body the route could be sent, as (bytes, Content-Type), with what the open route answers it:
# 201, 400, 400, 400, 415 and 400 (the list), in that order, asserted in
# test_open_each_body_gets_fr01s_own_answer below. Closed, every one is the same 403.
BODIES = {
    "valid": (json.dumps(VALID).encode(), "application/json"),
    "empty-object": (b"{}", "application/json"),
    "no-body": (b"", "application/json"),
    "malformed-json": (b"{not json", "application/json"),
    "a-form-body": (b"name=Nadia&email=nadia%40example.com&password=x", "application/x-www-form-urlencoded"),
    "a-json-list": (b"[]", "application/json"),
}
OPEN_STATUS = {"valid": 201, "empty-object": 400, "no-body": 400, "malformed-json": 400, "a-form-body": 415,
               "a-json-list": 400}


@pytest.mark.parametrize("body", BODIES)
def test_open_each_body_gets_fr01s_own_answer(api_client, body):
    data, content_type = BODIES[body]

    response = send(api_client, data, content_type)

    assert response.status_code == OPEN_STATUS[body], response.content


@pytest.mark.parametrize("caller", CALLERS)
@pytest.mark.parametrize("body", BODIES)
def test_closed_every_body_from_every_caller_is_the_same_403(request, closed, caller, body):
    data, content_type = BODIES[body]

    response = send(client_for(request, caller), data, content_type)

    assert_closed(response)
    assert response["Content-Type"] == "application/json"


@pytest.mark.parametrize("caller", CALLERS)
def test_closed_the_reply_is_byte_identical_for_every_body_and_address(request, closed, employee, caller):
    """No reply tells an already registered address, a locked one or a new one apart, and none
    depends on the body. The open route answers a registered address with its 409."""
    employee.failed_attempts = 5
    employee.locked_until = timezone.now() + timedelta(minutes=15)
    employee.save(update_fields=["failed_attempts", "locked_until"])
    client = client_for(request, caller)
    bodies = list(BODIES.values())
    bodies += [(body, "application/json") for body in NESTED_BODIES.values()]
    bodies += [(json.dumps({**VALID, "email": address}).encode(), "application/json")
               for address in (employee.email, employee.email.upper(), "someone.unknown@example.com")]

    replies = {send(client, body, content_type).content for body, content_type in bodies}

    assert replies == {json.dumps(CLOSED, separators=(",", ":")).encode()}


@pytest.mark.parametrize("caller", CALLERS)
def test_closed_nothing_is_created(request, closed, caller, mailoutbox, error_log_file, audit_file):
    """Nothing the open route would create: no user, login record, session, device token or email, and
    nothing in the audit or error logs. A signed-in caller's existing session row is saved again, as
    on every request (SESSION_SAVE_EVERY_REQUEST), so the count of sessions is what is compared."""
    client = client_for(request, caller)
    counts = (User.objects.count(), LoginAttempt.objects.count(), Session.objects.count(),
              DeviceToken.objects.count())

    for data, content_type in BODIES.values():
        send(client, data, content_type)

    assert (User.objects.count(), LoginAttempt.objects.count(), Session.objects.count(),
            DeviceToken.objects.count()) == counts
    assert not User.objects.filter(email=VALID["email"]).exists()
    assert mailoutbox == []
    assert error_log_text(error_log_file) == ""
    assert not audit_file.exists() or audit_file.read_text(encoding="utf-8") == ""


def test_closed_a_signed_out_caller_is_given_no_cookie(closed, api_client):
    response = send(api_client, *BODIES["valid"])

    assert_closed(response)
    assert dict(response.cookies) == {}


@pytest.mark.parametrize("caller", CALLERS)
def test_the_closed_reply_carries_the_headers_the_open_routes_replies_carry(request, settings, caller):
    """Never-cache (D-76), nosniff, the frame refusal, JSON and ``Allow: POST``: the same headers as
    the open route's own 400 for an empty body, besides the length."""
    client = client_for(request, caller)
    open_reply = send(client, b"{}")
    settings.REGISTRATION_OPEN = False
    closed_reply = send(client, b"{}")

    assert open_reply.status_code == 400
    assert_closed(closed_reply)
    assert set(closed_reply.headers) == set(open_reply.headers)
    for name, value in open_reply.headers.items():
        if name not in ("Content-Length", "Expires"):
            assert closed_reply[name] == value, name
    directives = {directive.strip() for directive in closed_reply["Cache-Control"].split(",")}
    assert directives == NEVER_CACHE_DIRECTIVES
    assert "Expires" in closed_reply
    assert closed_reply["X-Content-Type-Options"] == "nosniff"
    assert closed_reply["Allow"] == "POST"
    assert "WWW-Authenticate" not in closed_reply


def test_the_setting_is_read_on_every_request(api_client, settings):
    """Not captured at import: each change applies to the next request, both ways."""
    assert send(api_client, b"{}").status_code == 400
    settings.REGISTRATION_OPEN = False
    assert_closed(send(api_client, b"{}"))
    settings.REGISTRATION_OPEN = True
    assert send(api_client, b"{}").status_code == 400


def test_only_a_real_true_opens_the_route(api_client, settings):
    """A setting holding anything but True, such as a string an override might give, is closed."""
    for value in ("True", 1, "yes", None):
        settings.REGISTRATION_OPEN = value
        assert_closed(send(api_client, *BODIES["valid"]))
    assert not User.objects.filter(email=VALID["email"]).exists()


def test_a_settings_module_without_the_name_counts_as_closed(api_client, settings):
    """``apps/core/registration.py`` counts a missing ``REGISTRATION_OPEN`` as closed, and so do its
    three readers: the register route's 403, the policy's ``false``, and no hosted.E007 with the
    hosted flag on (the route is closed, so there is nothing to refuse)."""
    from apps.core.checks import check_hosted_configuration

    settings.CALLREADY_HOSTED = True
    del settings.REGISTRATION_OPEN

    assert not hasattr(live_settings, "REGISTRATION_OPEN")
    assert_closed(send(api_client, *BODIES["valid"]))
    assert api_client.get(POLICY).json()["registration_open"] is False
    assert "hosted.E007" not in [message.id for message in check_hosted_configuration(None)]
    assert not User.objects.filter(email=VALID["email"]).exists()


@pytest.mark.parametrize("method", ["get", "put", "patch", "delete", "options"])
def test_closed_the_other_methods_answer_as_they_do_open(api_client, settings, method):
    open_reply = getattr(api_client, method)(REGISTER, {}, format="json")
    settings.REGISTRATION_OPEN = False
    closed_reply = getattr(api_client, method)(REGISTER, {}, format="json")

    assert open_reply.status_code == closed_reply.status_code == 405
    assert closed_reply.content == open_reply.content
    assert closed_reply["Allow"] == open_reply["Allow"] == "POST"


def browser_session(request, caller):
    """A signed-in client that enforces CSRF as a browser's session does, holding the ``csrftoken``
    cookie, which ``GET /api/auth/me`` sets (D-21). Returns the client and the cookie's token."""
    client = client_for(request, caller, enforce_csrf_checks=True)
    assert client.get("/api/auth/me").status_code == 200
    return client, client.cookies["csrftoken"].value


@pytest.mark.parametrize("caller", ["employee", "administrator"])
def test_closed_a_browser_session_with_the_cookie_but_no_header_meets_the_csrf_refusal_first(request, closed,
                                                                                             caller):
    """What did not move: a signed-in caller's unsafe request is checked for CSRF before the view
    (D-21, D-124). Holding the cookie and sending no ``X-CSRFToken``, it is DRF's CSRF 403 for a
    missing token, which carries no ``code``."""
    client, _token = browser_session(request, caller)

    response = send(client, *BODIES["valid"])

    assert response.status_code == 403
    assert response.json() == {"detail": "CSRF Failed: CSRF token missing."}


@pytest.mark.parametrize("caller", ["employee", "administrator"])
def test_closed_a_browser_session_with_the_cookie_and_its_header_gets_the_closed_403(request, closed, caller):
    """The web app's own path: signed in, the cookie held and ``X-CSRFToken`` sent with it, the CSRF
    check passes and the request meets the closed refusal."""
    client, token = browser_session(request, caller)

    response = client.generic("POST", REGISTER, data=json.dumps(VALID), content_type="application/json",
                              HTTP_X_CSRFTOKEN=token)

    assert_closed(response)
    assert not User.objects.filter(email=VALID["email"]).exists()


# --- The auth rate still comes first -------------------------------------------------------------------


def assert_rate_throttled(response):
    """DRF's 429: its own body, with no ``code``, and a ``Retry-After``."""
    assert response.status_code == 429, response.content
    assert set(response.json()) == {"detail"}
    assert response.json()["detail"].startswith("Request was throttled.")
    assert int(response["Retry-After"]) > 0


def test_closed_refusals_count_against_the_auth_rate_and_the_429_comes_first(closed, api_client):
    for number in range(AUTH_LIMIT):
        assert_closed(send(api_client, *BODIES["valid"]))

    assert_rate_throttled(send(api_client, *BODIES["valid"]))
    # The budget is login's too (D-26).
    assert_rate_throttled(api_client.post(LOGIN, {"email": "x@example.com", "password": "y"}, format="json"))
    # Another connecting address is not held.
    assert_closed(api_client.post(REGISTER, VALID, format="json", REMOTE_ADDR="192.0.2.50"))


def test_closed_a_budget_spent_on_login_answers_registration_with_the_429(closed, api_client):
    for number in range(AUTH_LIMIT):
        api_client.post(LOGIN, {"email": "x@example.com", "password": "y"}, format="json")

    assert_rate_throttled(send(api_client, *BODIES["valid"]))


# --- 3. S3-2c's faults on the closed route: no 500 -------------------------------------------------------


DEPTH = 100_000  # past CPython's C recursion limit on Windows (3,000) and on Linux (10,000)
NESTED_BODIES = {
    "unclosed-list": b"[" * DEPTH,
    "balanced-list": b"[" * DEPTH + b"]" * DEPTH,
    "balanced-object": b'{"a":' * DEPTH + b"1" + b"}" * DEPTH,
}


@pytest.mark.parametrize("caller", CALLERS)
@pytest.mark.parametrize("body", NESTED_BODIES)
def test_closed_a_deeply_nested_body_is_the_403_unparsed(request, closed, error_log_file, caller, body):
    response = send(client_for(request, caller), NESTED_BODIES[body])

    assert_closed(response)
    assert "Traceback" not in error_log_text(error_log_file)


# A lone surrogate as the JSON escape a client sends (json.dumps escapes it), and a NUL.
LONE_SURROGATE_BODY = json.dumps({**VALID, "name": "ab\ud800cd"}).encode()
NUL_BODY = json.dumps({**VALID, "name": "ab\u0000cd"}).encode()


@pytest.mark.parametrize("body", [LONE_SURROGATE_BODY, NUL_BODY], ids=["lone-surrogate", "nul"])
def test_a_lone_surrogate_or_a_nul_in_a_json_string_is_no_500_open_or_closed(api_client, settings,
                                                                           error_log_file, body):
    """Open, ``CharField``'s own refusal of the name, as S3-2c left it; closed, the 403, unparsed."""
    opened = send(api_client, body)
    settings.REGISTRATION_OPEN = False
    closed_reply = send(api_client, body)

    assert opened.status_code == 400 and list(opened.json()) == ["name"]
    assert_closed(closed_reply)
    assert not User.objects.filter(email=VALID["email"]).exists()
    assert "Traceback" not in error_log_text(error_log_file)


def test_closed_a_nul_in_a_query_parameter_is_the_403(closed, api_client):
    assert_closed(send(api_client, *BODIES["valid"], path=f"{REGISTER}?x=ab%00cd"))


class _Unread(BytesIO):
    """A request body that fails the test if anything reads it."""

    def read(self, *args, **kwargs):
        raise AssertionError("the body was read")

    readline = read


def _environ(content_type, body):
    return {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": REGISTER,
        "SCRIPT_NAME": "",
        "QUERY_STRING": "",
        "SERVER_NAME": "testserver",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "HTTP_HOST": "testserver",
        "REMOTE_ADDR": "127.0.0.1",
        "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": "http",
        "wsgi.input": _Unread(body),
        "wsgi.errors": BytesIO(),
        "wsgi.multithread": True,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
    }


def _call_the_served_application(environ):
    """Call the application ``config/wsgi.py`` hands a WSGI server; return (status, headers, body).
    Django's handler closes the database connection when a request starts and finishes, which would
    close the test's own transaction, so that receiver is disconnected meanwhile, as the Django test
    client and ``test_nul_in_requests.py`` do."""
    from django.core.signals import request_finished, request_started
    from django.db import close_old_connections

    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"], captured["headers"] = status, dict(headers)

    request_started.disconnect(close_old_connections)
    request_finished.disconnect(close_old_connections)
    try:
        chunks = served_application(environ, start_response)
        body = b"".join(chunks)
        getattr(chunks, "close", lambda: None)()
    finally:
        request_started.connect(close_old_connections)
        request_finished.connect(close_old_connections)
    return captured["status"], captured["headers"], body


def test_closed_through_the_served_application_the_403_comes_without_reading_the_body(closed):
    """The served application, with a body that fails the test if any byte of it is read."""
    status, headers, body = _call_the_served_application(
        _environ("application/json", json.dumps(VALID).encode()))

    assert status.startswith("403 "), status
    assert json.loads(body) == CLOSED
    assert headers["Content-Type"] == "application/json"


def test_closed_an_unreadable_content_type_is_still_the_header_checks_400(closed):
    """``config/wsgi.py`` refuses it before Django, open or closed (S3-2c)."""
    status, _headers, body = _call_the_served_application(
        _environ("application/json; charset*=utf-8''utf-8%00", json.dumps(VALID).encode()))

    assert status == "400 Bad Request"
    assert json.loads(body) == {"detail": CHARSET_NOT_UTF8_MESSAGE}


# --- 4. GET /api/auth/lockout-policy's registration_open --------------------------------------------------


@pytest.mark.parametrize("caller", CALLERS)
@pytest.mark.parametrize("state", [True, False], ids=["open", "closed"])
def test_the_policy_reports_the_setting_to_every_caller(request, settings, caller, state):
    settings.REGISTRATION_OPEN = state

    response = client_for(request, caller).get(POLICY)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == POLICY_KEYS
    assert body["registration_open"] is state
    assert f'"registration_open":{json.dumps(state)}'.encode() in response.content


@pytest.mark.parametrize("state", [True, False], ids=["open", "closed"])
def test_the_policy_is_the_same_reply_for_every_caller(request, settings, state):
    settings.REGISTRATION_OPEN = state

    replies = {client_for(request, caller).get(POLICY).content for caller in CALLERS}

    assert len(replies) == 1


def test_the_policy_reads_the_setting_on_every_request(api_client, settings):
    assert api_client.get(POLICY).json()["registration_open"] is True
    settings.REGISTRATION_OPEN = False
    assert api_client.get(POLICY).json()["registration_open"] is False
    settings.REGISTRATION_OPEN = True
    assert api_client.get(POLICY).json()["registration_open"] is True


@pytest.mark.parametrize("value", ["True", 1, None])
def test_the_policy_reports_closed_for_anything_but_a_real_true(api_client, settings, value):
    settings.REGISTRATION_OPEN = value

    assert api_client.get(POLICY).json()["registration_open"] is False


@pytest.mark.parametrize("caller", CALLERS)
def test_closed_the_policy_and_the_register_route_agree(request, closed, caller):
    client = client_for(request, caller)

    assert client.get(POLICY).json()["registration_open"] is False
    assert_closed(send(client, *BODIES["valid"]))


@pytest.mark.parametrize("caller", CALLERS)
def test_open_the_policy_and_the_register_route_agree(request, caller):
    """Open, the route validates as FR-01 does: field errors for an empty body, then the account."""
    client = client_for(request, caller)

    assert client.get(POLICY).json()["registration_open"] is True
    refused = send(client, b"{}")
    assert refused.status_code == 400
    assert set(refused.json()) == {"name", "email", "password"}
    created = send(client, *BODIES["valid"])
    assert created.status_code == 201
    assert created.json()["email"] == VALID["email"]
