"""CallReady S3-2b (C-02, the S3-2 row): a request whose session cookie names no live session writes
no session row, on any route (``config.middleware.SessionMiddleware``).

The five routes are the ones that never load the session, where Django's own middleware wrote a new
empty row for such a cookie: the device sign-in, the self-revoke and the sync (the three the
backlog's line for S3-2b names), the web app's page route and an unmatched path. Each is tried with
the three kinds of dead cookie (made up, expired, ended by a sign-out), and each must:

- leave the session table's row count unchanged;
- delete the cookie: an empty value with ``max-age`` 0, as every session-authenticated route
  already did;
- sign nobody in.

Then what must not move: a live session's cookie on the same five routes still slides its expiry
and comes back under the same key; a request with no cookie costs no query; a dead cookie costs one
query, the read of the row it names; a 5xx reply saves nothing; signing in with a dead cookie makes
one new row under a new key. One test runs one route with Django's own middleware in place of the
project's, and shows the row being written, so these tests would fail without the fix.

A cookie that cannot be a session key (``config.middleware.could_be_a_session_key``) is no session:
no query, no row, the cookie deleted. A value holding a NUL, which Django's cookie parser makes from
an escaped ``\\000`` in a quoted cookie, made the session lookup fail with a 500 before that check
(``security-reviewer``, S3-2b); the sync's half of that is in ``test_cr06_sync_slots.py``.

Every address and name is invented (the root CLAUDE.md allows no real personal data).
"""

import datetime

import pytest
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api import application_sync
from apps.api.tests.cr06_routes import LOGIN_URL, REVOKE_URL, SIGN_IN_URL, SYNC_URL, make_token
from apps.api.tests.test_cr06_device_sign_in import dead_session_key, signed_in_sessions
from config.middleware import SESSION_KEY_CHARACTERS, SESSION_KEY_LENGTH, could_be_a_session_key
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

PAGE_ROUTE = "/devices"  # one of the web app's client routes, answered by config.spa.index
UNMATCHED_PATH = "/api/no-such-route"
INDEX_HTML = b"<!doctype html><title>Stand-in build</title>"
KINDS = ["made up", "expired", "signed out"]
ROUTES = ["device sign-in", "self-revoke", "sync", "page route", "unmatched path"]
EXPECTED_STATUS = {
    "device sign-in": 201,
    "self-revoke": 204,
    "sync": 200,
    "page route": 200,
    "unmatched path": 404,
}


@pytest.fixture
def page_build(tmp_path, settings):
    """A stand-in for the web app's build, so the page route answers its ``index.html``."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_bytes(INDEX_HTML)
    settings.SPA_DIST_DIR = dist
    return dist


def request_with_cookie(route, user, cookie_value):
    """One request to ``route`` carrying ``sessionid=<cookie_value>`` and nothing else of a
    session; the token routes carry a fresh token of ``user``'s too."""
    cookie = {"HTTP_COOKIE": f"{settings.SESSION_COOKIE_NAME}={cookie_value}"}
    client = APIClient()
    if route == "device sign-in":
        return client.post(
            SIGN_IN_URL,
            {"email": user.email, "password": PASSWORD, "device_name": "Second test phone"},
            format="json",
            **cookie,
        )
    if route in ("self-revoke", "sync"):
        _, token = make_token(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        if route == "self-revoke":
            return client.post(REVOKE_URL, **cookie)
        return client.get(SYNC_URL, **cookie)
    if route == "page route":
        return client.get(PAGE_ROUTE, **cookie)
    return client.get(UNMATCHED_PATH, **cookie)


def assert_deleted(response):
    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie.value == ""
    assert cookie["max-age"] == 0


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("route", ROUTES)
def test_a_dead_session_cookie_writes_no_row_and_is_deleted(session_client, page_build, route, kind):
    """From both roles: each route answers as it would with no cookie, writes no session row,
    deletes the cookie and signs nobody in."""
    dead = dead_session_key(session_client.user, kind)
    sessions = Session.objects.count()

    response = request_with_cookie(route, session_client.user, dead)

    assert response.status_code == EXPECTED_STATUS[route], response.content
    assert Session.objects.count() == sessions
    assert not Session.objects.filter(session_key=dead, expire_date__gt=timezone.now()).exists()
    assert_deleted(response)
    # The client fixture's own session is the one live, signed-in session; the dead cookie made none.
    live_keys = {session.session_key for session in signed_in_sessions()}
    assert live_keys == {session_client.client.cookies[settings.SESSION_COOKIE_NAME].value}


@pytest.mark.parametrize("route", ROUTES)
def test_a_live_session_cookie_still_slides_its_expiry_and_keeps_its_key(session_client, page_build, route):
    """SESSION_SAVE_EVERY_REQUEST still saves a live session on every route, the five that never
    load it included: its expiry moves forward and its cookie comes back under the same key."""
    key = session_client.client.cookies[settings.SESSION_COOKIE_NAME].value
    earlier = timezone.now() + datetime.timedelta(minutes=1)
    Session.objects.filter(session_key=key).update(expire_date=earlier)
    sessions = Session.objects.count()

    response = request_with_cookie(route, session_client.user, key)

    assert response.status_code == EXPECTED_STATUS[route], response.content
    assert Session.objects.get(session_key=key).expire_date > earlier
    assert response.cookies[settings.SESSION_COOKIE_NAME].value == key
    assert Session.objects.count() == sessions


@pytest.mark.parametrize("path", [UNMATCHED_PATH, PAGE_ROUTE])
def test_a_request_with_no_session_cookie_costs_no_query(page_build, path):
    """The phone sends no cookie: the session is never read, and nothing is set."""
    with CaptureQueriesContext(connection) as queries:
        response = APIClient().get(path)
    assert response.status_code in (200, 404)
    assert queries.captured_queries == []
    assert settings.SESSION_COOKIE_NAME not in response.cookies


@pytest.mark.parametrize("kind", KINDS)
def test_a_dead_session_cookie_costs_one_query_the_read_of_its_row(employee, kind):
    """One read of the row the cookie names, and no write: before S3-2b the same request also read
    the session table again, to check a new key was unused, and inserted the new row."""
    dead = dead_session_key(employee, kind)
    with CaptureQueriesContext(connection) as queries:
        response = APIClient().get(UNMATCHED_PATH, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={dead}")
    assert response.status_code == 404
    sql = [query["sql"] for query in queries.captured_queries]
    assert len(sql) == 1, sql
    assert sql[0].startswith("SELECT") and '"django_session"' in sql[0], sql


def test_with_djangos_own_session_middleware_the_same_request_writes_a_row(employee, settings):
    """The contrast, so the tests above fail without the fix: with Django's own middleware in the
    project's place, a made-up cookie on an unmatched path writes a new, empty session row and the
    reply carries its new key. It costs the read of the row the cookie names, a second read to check
    the new key is unused, and the insert."""
    settings.MIDDLEWARE = [
        "django.contrib.sessions.middleware.SessionMiddleware"
        if entry == "config.middleware.SessionMiddleware"
        else entry
        for entry in settings.MIDDLEWARE
    ]
    dead = dead_session_key(employee, "made up")
    sessions = Session.objects.count()

    with CaptureQueriesContext(connection) as queries:
        response = APIClient().get(UNMATCHED_PATH, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={dead}")

    assert response.status_code == 404
    on_sessions = [query["sql"] for query in queries.captured_queries if '"django_session"' in query["sql"]]
    assert [sql.split()[0] for sql in on_sessions] == ["SELECT", "SELECT", "INSERT"], on_sessions
    assert Session.objects.count() == sessions + 1
    new_key = response.cookies[settings.SESSION_COOKIE_NAME].value
    assert new_key and new_key != dead
    assert Session.objects.get(session_key=new_key).get_decoded() == {}


# --- A cookie that cannot be a session key ------------------------------------------------------------

# Escaped as Django's cookie parser reads it: ``\000`` inside quotes becomes a NUL.
NUL_COOKIE = 'sessionid="aaaaaaaa' + chr(92) + '000bbbbbbbb"'
NOT_KEYS = {
    "over long": "a" * 4000,
    "upper case": "A" * SESSION_KEY_LENGTH,
    "not ascii": "\u00e9" * SESSION_KEY_LENGTH,
    "31 characters": "a" * (SESSION_KEY_LENGTH - 1),
    "a punctuation mark": "a" * (SESSION_KEY_LENGTH - 1) + "-",
}


def test_the_session_engine_is_the_database_engine_whose_keys_the_shape_check_knows():
    """The shape check is the database engine's: another engine's keys may have another shape."""
    assert settings.SESSION_ENGINE == "django.contrib.sessions.backends.db"


def test_every_key_the_engine_makes_has_the_shape_the_middleware_accepts():
    for _ in range(5):
        store = SessionStore()
        store.create()
        key = store.session_key
        assert len(key) == SESSION_KEY_LENGTH and set(key) <= SESSION_KEY_CHARACTERS, key
        assert could_be_a_session_key(key)


@pytest.mark.parametrize("value", list(NOT_KEYS.values()), ids=list(NOT_KEYS))
def test_a_value_that_cannot_be_a_key_runs_no_query_writes_no_row_and_is_deleted(page_build, value):
    sessions = Session.objects.count()
    cookie = f"{settings.SESSION_COOKIE_NAME}={value}"
    for path in (UNMATCHED_PATH, PAGE_ROUTE):
        with CaptureQueriesContext(connection) as queries:
            response = APIClient().get(path, HTTP_COOKIE=cookie)
        assert response.status_code in (200, 404), path
        assert queries.captured_queries == [], path
        assert_deleted(response)
    assert Session.objects.count() == sessions


def test_a_cookie_holding_a_nul_is_no_session_on_an_unmatched_path_and_logs_nothing(error_log_file):
    """``security-reviewer``'s request, anonymous: before the shape check it answered 500 and logged
    a traceback to the error file."""
    with CaptureQueriesContext(connection) as queries:
        response = APIClient().get(UNMATCHED_PATH, HTTP_COOKIE=NUL_COOKIE)
    assert response.status_code == 404
    assert queries.captured_queries == []
    assert_deleted(response)
    assert not error_log_file.exists() or error_log_file.read_text(encoding="utf-8") == ""


# --- What must not move, continued ----------------------------------------------------------------------


def test_a_5xx_reply_with_a_dead_cookie_writes_no_row_and_leaves_the_cookie(employee, monkeypatch):
    """The middleware leaves a 5xx reply to Django, which saves nothing on one: no row, and a
    well-shaped cookie naming no live session is not deleted. Without the status check the cookie
    would be deleted here."""
    def broken(request):
        raise RuntimeError("the build failed")

    monkeypatch.setattr(application_sync, "sync_reply", broken)
    dead = dead_session_key(employee, "made up")
    _, token = make_token(employee)
    sessions = Session.objects.count()
    client = APIClient(raise_request_exception=False)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    response = client.get(SYNC_URL, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={dead}")

    assert response.status_code == 500
    assert Session.objects.count() == sessions
    assert settings.SESSION_COOKIE_NAME not in response.cookies


@pytest.mark.parametrize("kind", KINDS)
def test_signing_in_with_a_dead_cookie_makes_one_row_under_a_new_key(employee, kind):
    """The web sign-in still starts a session as before: one new row, under a new key, signing the
    user in."""
    dead = dead_session_key(employee, kind)
    sessions = Session.objects.count()

    response = APIClient().post(
        LOGIN_URL, {"email": employee.email, "password": PASSWORD}, format="json",
        HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={dead}",
    )

    assert response.status_code == 200, response.content
    new_key = response.cookies[settings.SESSION_COOKIE_NAME].value
    assert new_key and new_key != dead
    assert Session.objects.count() == sessions + 1
    assert Session.objects.get(session_key=new_key).get_decoded()[SESSION_KEY] == str(employee.pk)
