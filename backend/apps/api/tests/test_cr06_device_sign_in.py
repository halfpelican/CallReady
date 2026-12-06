"""CallReady CR-06 (S2-4; C-02, "Addition, S2-4"): ``POST /api/auth/device-token``, the phone's sign-in.

The route shares login's credential and lockout decision (ruling 7), and
``test_cr06_sign_in_lockout.py`` holds the two routes to the same refusals, byte for byte, and to one
failure counter; ``test_cr06_sign_in_concurrency.py`` holds them to it under concurrency. Here: the
201 and what is stored for it; the reply is ``no-store`` and no reply sets a cookie; a session alone
gets nothing; the body is JSON and is checked whole before any password; the device name's rules;
the cap of 10 and its pruning; the third constraint, that a password changed after it was checked
issues nothing; a sign-in that upgrades the stored hash; and the handler's ``sensitive_variables``.

Every address and name is invented (the root CLAUDE.md allows no real personal data).
"""

import datetime
import hashlib
import unicodedata

import pytest
from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.utils import timezone
from django.views.debug import ExceptionReporter
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

import apps.api.views as views
from apps.accounts.models import User
from apps.api.application_devices import (
    DEVICE_NAME_CHARACTERS_MESSAGE,
    DEVICE_NAME_NOT_TEXT_MESSAGE,
    TOO_MANY_DEVICES_CODE,
    TOO_MANY_DEVICES_MESSAGE,
)
from apps.api.tests.cr06_routes import (
    LOGIN_URL,
    PHONE_NAME,
    REVOKE_URL,
    SIGN_IN_URL,
    device_sign_in,
    make_token,
    token_client,
    web_login,
)
from apps.applications import device_tokens
from apps.applications.device_tokens import (
    TOKEN_CHARACTERS,
    TOKEN_SHAPE,
    is_live,
    password_fingerprint,
)
from apps.applications.models import DeviceToken
from apps.core.constants import (
    DEVICE_NAME_MAX_LENGTH,
    DEVICE_TOKEN_IDLE_LIFETIME,
    LOCKOUT_DURATION,
    LOCKOUT_THRESHOLD,
    MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT,
)
from config.middleware import could_be_a_session_key
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

INVALID = {"detail": "Invalid email or password."}
NEW_PASSWORD = "Fresh-Lantern-42-Orbit"  # passes AUTH_PASSWORD_VALIDATORS for both fixtures' users


def lock(user, remaining=LOCKOUT_DURATION, attempts=LOCKOUT_THRESHOLD):
    user.failed_attempts = attempts
    user.locked_until = timezone.now() + remaining
    user.save(update_fields=["failed_attempts", "locked_until"])


def counters(user):
    user.refresh_from_db()
    return user.failed_attempts, user.locked_until


def fill_to_the_cap(user, live=MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT):
    for number in range(live):
        make_token(user, f"Test phone {number}")


# --- The 201 -------------------------------------------------------------------------------------


def test_a_sign_in_returns_a_token_once_and_stores_only_its_hash(session_client):
    """From each role: the 201 is ``{token, device: {id, name, created_at}}``, the token 43
    characters of URL-safe base64, and the row holds the token's SHA-256, the fingerprint of the hash
    the password was verified against, and two equal times."""
    user = session_client.user
    before = timezone.now()
    response = device_sign_in(APIClient(), user.email, device_name="  Test phone  ")
    after = timezone.now()

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"token", "device"}
    assert set(body["device"]) == {"id", "name", "created_at"}
    token = body["token"]
    assert len(token) == TOKEN_CHARACTERS and TOKEN_SHAPE.fullmatch(token)

    device = DeviceToken.objects.get()
    user.refresh_from_db()
    assert str(device.id) == body["device"]["id"]
    assert device.user_id == user.pk
    assert device.name == body["device"]["name"] == "Test phone"  # trimmed
    assert device.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert device.password_fingerprint == hashlib.sha256(user.password.encode()).hexdigest()
    assert device.created_at == device.last_used_at
    assert before <= device.created_at <= after
    # The token itself is in no column.
    assert token not in {device.name, device.token_hash, device.password_fingerprint}


def test_the_token_works_and_is_its_users(session_client):
    token = device_sign_in(APIClient(), session_client.user.email).json()["token"]
    device = DeviceToken.objects.get()
    assert is_live(device, timezone.now())
    assert token_client(token).post(REVOKE_URL).status_code == 204
    assert not DeviceToken.objects.exists()


def test_each_sign_in_issues_a_different_token(employee):
    first = device_sign_in(APIClient(), employee.email).json()["token"]
    second = device_sign_in(APIClient(), employee.email).json()["token"]
    assert first != second
    assert DeviceToken.objects.filter(user=employee).count() == 2


def test_the_reply_is_never_cached(employee):
    response = device_sign_in(APIClient(), employee.email)
    assert response.status_code == 201
    directives = {directive.strip() for directive in response["Cache-Control"].split(",")}
    assert "no-store" in directives


def test_a_device_sign_in_writes_no_last_login(employee):
    """A device sign-in is not a web sign-in: Django's login, which writes last_login_at and so also
    ends a pending reset link, is not called (the S2-4 brief: no django_login on this route)."""
    assert device_sign_in(APIClient(), employee.email).status_code == 201
    employee.refresh_from_db()
    assert employee.last_login is None


def test_the_web_logins_remember_key_is_ignored(employee):
    response = APIClient().post(
        SIGN_IN_URL,
        {"email": employee.email, "password": PASSWORD, "device_name": PHONE_NAME, "remember": "nonsense"},
        format="json",
    )
    assert response.status_code == 201


# --- No cookie, no session -------------------------------------------------------------------


def test_no_reply_of_the_sign_in_sets_a_cookie(employee, administrator, monkeypatch):
    """Every status the route gives, to a client holding no cookie: 201, 409, 400, 401, 403, 415 and
    429. None sets a cookie, the session's or the CSRF token's."""
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, "auth": "6/min"}
    )
    fill_to_the_cap(administrator, MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT - 1)
    lock(employee)
    client = APIClient()

    responses = [
        device_sign_in(client, administrator.email),  # the tenth token
        device_sign_in(client, administrator.email),  # the cap
        client.post(SIGN_IN_URL, {}, format="json"),
        device_sign_in(client, "nobody@example.com"),
        device_sign_in(client, employee.email),  # locked, right password
        client.post(SIGN_IN_URL, data="email=x", content_type="text/plain"),
        device_sign_in(client, administrator.email),  # past the rate
    ]

    assert [response.status_code for response in responses] == [201, 409, 400, 401, 403, 415, 429]
    for response in responses:
        assert len(response.cookies) == 0, (response.status_code, response.cookies)
    assert len(client.cookies) == 0


def test_a_session_alone_gets_no_token(session_client):
    """The route has no authenticator, so a session is never read: without the password there is
    nothing to decide on. No token, no new session, and no CSRF cookie. The cookie names a live
    session, so Django's session middleware (SESSION_SAVE_EVERY_REQUEST) may send it back refreshed,
    under the same key: the session the browser already held, not one this route made. A cookie
    naming no live session is the next test's."""
    client = session_client.client
    session_key = client.cookies[settings.SESSION_COOKIE_NAME].value
    sessions = Session.objects.count()

    for body in ({}, {"device_name": PHONE_NAME}, {"email": session_client.user.email, "device_name": PHONE_NAME}):
        response = client.post(SIGN_IN_URL, body, format="json")
        assert response.status_code == 400, body
        assert "password" in response.json()
        assert settings.CSRF_COOKIE_NAME not in response.cookies
        if settings.SESSION_COOKIE_NAME in response.cookies:
            assert response.cookies[settings.SESSION_COOKIE_NAME].value == session_key

    assert not DeviceToken.objects.exists()
    assert Session.objects.count() == sessions


# The three cases of a session cookie on the two routes that never load the session (the contract's
# "Cookies"): none, which is the phone's case, above; one naming a live session; one naming none.

# Made up, but shaped as the database engine's keys are, 32 lower-case letters or digits, so the
# session middleware reads the row it names rather than refusing it unread (config/middleware.py,
# ``could_be_a_session_key``; the test below holds it to that shape).
MADE_UP_SESSION_KEY = "madeupsessionkey" * 2


def test_the_made_up_key_has_the_shape_the_session_middleware_reads():
    assert could_be_a_session_key(MADE_UP_SESSION_KEY)


def dead_session_key(user, kind):
    """A session cookie's value that names no live session: made up, or a real session of ``user``
    that has expired, or one a sign-out has ended."""
    if kind == "made up":
        return MADE_UP_SESSION_KEY
    client = APIClient()
    client.force_login(user)
    key = client.cookies[settings.SESSION_COOKIE_NAME].value
    if kind == "expired":
        Session.objects.filter(session_key=key).update(expire_date=timezone.now() - datetime.timedelta(seconds=1))
    else:
        assert client.post("/api/auth/logout").status_code == 200
        assert not Session.objects.filter(session_key=key).exists()
    return key


def signed_in_sessions():
    """Live sessions that sign someone in."""
    return [
        session for session in Session.objects.filter(expire_date__gt=timezone.now())
        if SESSION_KEY in session.get_decoded()
    ]


@pytest.mark.parametrize("kind", ["made up", "expired", "signed out"])
@pytest.mark.parametrize("route", ["sign-in", "self-revoke"])
def test_a_cookie_naming_no_live_session_is_deleted_and_writes_no_session_row(employee, route, kind):
    """Neither route loads the session. Until S3-2b, Django's session middleware, saving on every
    request, then wrote a new, empty session row and sent its cookie under a new key. Since S3-2b
    the project's session middleware loads the session the cookie names before it saves
    (config/middleware.py), finds none, and deletes the cookie, as every session-authenticated route
    does: no row is written, nobody is signed in, the sign-in issues no token, and the reply sets no
    CSRF cookie. ``test_dead_session_cookie.py`` holds the sync, the page route and an unmatched path
    to the same."""
    dead_key = dead_session_key(employee, kind)
    device, token = make_token(employee)
    sessions = Session.objects.count()
    client = APIClient()
    client.cookies[settings.SESSION_COOKIE_NAME] = dead_key

    if route == "sign-in":
        response = client.post(SIGN_IN_URL, {"email": employee.email, "device_name": PHONE_NAME}, format="json")
        assert response.status_code == 400
        assert list(DeviceToken.objects.values_list("pk", flat=True)) == [device.pk]
    else:
        response = token_client(token).post(REVOKE_URL, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={dead_key}")
        assert response.status_code == 204

    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie.value == ""
    assert cookie["max-age"] == 0
    assert Session.objects.count() == sessions
    assert signed_in_sessions() == []
    assert settings.CSRF_COOKIE_NAME not in response.cookies


def test_a_session_route_deletes_such_a_cookie_and_so_does_either_route_for_a_value_too_short_to_be_a_key(employee):
    """A session-authenticated route loads the session, finds none, and deletes the cookie, writing
    no row; since S3-2b the two token routes do the same (the test above). A value under 8
    characters is no key at all, so the two token routes deleted it even before."""
    sessions = Session.objects.count()

    client = APIClient()
    client.cookies[settings.SESSION_COOKIE_NAME] = MADE_UP_SESSION_KEY
    on_a_session_route = client.get("/api/roles")
    assert on_a_session_route.status_code == 401
    assert on_a_session_route.cookies[settings.SESSION_COOKIE_NAME].value == ""

    short = APIClient()
    short.cookies[settings.SESSION_COOKIE_NAME] = "short"
    on_the_sign_in = short.post(SIGN_IN_URL, {}, format="json")
    assert on_the_sign_in.status_code == 400
    assert on_the_sign_in.cookies[settings.SESSION_COOKIE_NAME].value == ""

    assert Session.objects.count() == sessions


def test_a_live_session_cookie_comes_back_under_the_same_key_on_the_self_revoke(session_client):
    """The second case on the other route: a live session's cookie, refreshed, same key, and the
    session is the one the browser held, still signed in as before. The token is what signs the phone
    out; the session is untouched."""
    _, token = make_token(session_client.user)
    session_key = session_client.client.cookies[settings.SESSION_COOKIE_NAME].value
    sessions = Session.objects.count()

    response = token_client(token).post(REVOKE_URL, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={session_key}")

    assert response.status_code == 204
    if settings.SESSION_COOKIE_NAME in response.cookies:
        assert response.cookies[settings.SESSION_COOKIE_NAME].value == session_key
    assert Session.objects.count() == sessions
    assert Session.objects.get(session_key=session_key).get_decoded()[SESSION_KEY] == str(session_client.user.pk)


def test_a_session_with_a_wrong_password_is_counted_like_anyone_else(session_client):
    response = device_sign_in(session_client.client, session_client.user.email, "wrong password")
    assert response.status_code == 401
    assert response.json() == INVALID
    assert counters(session_client.user)[0] == 1
    assert not DeviceToken.objects.exists()


# --- The body ------------------------------------------------------------------------------------


def test_a_body_that_is_not_json_is_the_logins_415_and_counts_nothing(employee):
    login = APIClient().post(LOGIN_URL, data=f"email={employee.email}", content_type="text/plain")
    device = APIClient().post(SIGN_IN_URL, data=f"email={employee.email}", content_type="text/plain")
    form = APIClient().post(SIGN_IN_URL, {"email": employee.email, "password": PASSWORD, "device_name": PHONE_NAME})

    assert device.status_code == login.status_code == form.status_code == 415
    assert device.content == login.content
    assert counters(employee) == (0, None)
    assert not DeviceToken.objects.exists()


@pytest.mark.parametrize("address", ["not-an-address", "two@@example.com", "@example.com", ""])
def test_a_malformed_address_is_the_logins_400_byte_for_byte(employee, address):
    login = web_login(APIClient(), address)
    device = device_sign_in(APIClient(), address)
    assert device.status_code == login.status_code == 400
    assert device.content == login.content


def test_the_address_is_matched_as_login_matches_it(employee):
    assert device_sign_in(APIClient(), "  Employee@EXAMPLE.com ").status_code == 201


@pytest.mark.parametrize(
    "device_name",
    [
        "",
        "   ",
        "x" * (DEVICE_NAME_MAX_LENGTH + 1),
        "Test\nphone",
        "Test\tphone",
        "Test\x07phone",  # BEL, a control character (Cc)
        "Test\N{ZERO WIDTH SPACE}phone",  # a format character (Cf)
        "Test\N{RIGHT-TO-LEFT OVERRIDE}phone",  # a format character (Cf)
        "Test\N{LINE SEPARATOR}phone",  # Zl
        "Test\N{PARAGRAPH SEPARATOR}phone",  # Zp
        "Test" + chr(0xE000) + "phone",  # private use (Co)
        "Test" + chr(0x0378) + "phone",  # unassigned in the server's Unicode tables (Cn)
        "Dev \N{MAN}\N{ZERO WIDTH JOINER}\N{PERSONAL COMPUTER}",  # an emoji sequence joined by a ZWJ (Cf)
        "Test\x00phone",  # NUL, refused by DRF's own field
        None,
        8,
        True,
        ["Test phone"],
        {"name": "Test phone"},
    ],
    ids=["empty", "spaces", "too long", "line break", "tab", "bell", "zero width", "rtl override",
         "line separator", "paragraph separator", "private use", "unassigned", "zwj emoji", "nul",
         "null", "a number", "a boolean", "a list", "an object"],
)
def test_a_bad_device_name_is_400_before_any_password_is_checked(employee, device_name):
    """Refused with a field error and, the password being wrong too, no failed attempt counted:
    the body is checked before ``authenticate()``."""
    response = APIClient().post(
        SIGN_IN_URL, {"email": employee.email, "password": "wrong password", "device_name": device_name},
        format="json",
    )
    assert response.status_code == 400
    assert list(response.json()) == ["device_name"]
    assert counters(employee) == (0, None)
    assert not DeviceToken.objects.exists()


@pytest.mark.parametrize(
    "device_name",
    [
        "Test\N{RIGHT-TO-LEFT OVERRIDE}phone",
        "Test\N{LINE SEPARATOR}phone",
        "Test\N{PARAGRAPH SEPARATOR}phone",
        "Test" + chr(0xE000) + "phone",
        "Test" + chr(0x0378) + "phone",
        "Dev \N{MAN}\N{ZERO WIDTH JOINER}\N{PERSONAL COMPUTER}",
    ],
    ids=["format", "line separator", "paragraph separator", "private use", "unassigned", "zwj emoji"],
)
def test_a_refused_character_gets_the_characters_message(employee, device_name):
    response = device_sign_in(APIClient(), employee.email, device_name=device_name)
    assert response.json() == {"device_name": [DEVICE_NAME_CHARACTERS_MESSAGE]}


def test_the_unassigned_case_is_unassigned_in_this_python():
    """The Cn case above stays a test of Cn only while the server's Unicode tables leave U+0378
    unassigned; a later Python that assigns it fails here first, not as a puzzling 201."""
    assert unicodedata.category(chr(0x0378)) == "Cn"


@pytest.mark.parametrize("device_name", [8, 8.5, True, False, ["Test phone"], {"name": "Test phone"}],
                         ids=["an integer", "a decimal", "true", "false", "a list", "an object"])
def test_a_device_name_that_is_not_a_json_string_is_refused_and_never_stored(employee, device_name):
    """DRF's own CharField would read ``8`` as "8"; the route refuses anything but a JSON string,
    with one message that repeats nothing, as S2-3's link route refuses a number for ``document``."""
    response = device_sign_in(APIClient(), employee.email, device_name=device_name)
    assert response.status_code == 400
    assert response.json() == {"device_name": [DEVICE_NAME_NOT_TEXT_MESSAGE]}
    assert not DeviceToken.objects.exists()


def test_a_null_device_name_is_drfs_null_refusal(employee):
    response = device_sign_in(APIClient(), employee.email, device_name=None)
    assert response.status_code == 400
    assert response.json() == {"device_name": ["This field may not be null."]}


def test_a_missing_device_name_is_400(employee):
    response = APIClient().post(SIGN_IN_URL, {"email": employee.email, "password": PASSWORD}, format="json")
    assert response.status_code == 400
    assert response.json() == {"device_name": ["This field is required."]}


@pytest.mark.parametrize(
    "device_name, stored",
    [
        ("x" * DEVICE_NAME_MAX_LENGTH, "x" * DEVICE_NAME_MAX_LENGTH),
        ("  " + "x" * DEVICE_NAME_MAX_LENGTH + "  ", "x" * DEVICE_NAME_MAX_LENGTH),
        ("Pixel 8 · work", "Pixel 8 · work"),
        ("Phone 📱", "Phone 📱"),
    ],
    ids=["the longest", "the longest once trimmed", "punctuation", "an emoji"],
)
def test_a_device_name_up_to_the_limit_once_trimmed_is_accepted(employee, device_name, stored):
    response = device_sign_in(APIClient(), employee.email, device_name=device_name)
    assert response.status_code == 201
    assert DeviceToken.objects.get().name == stored


# --- The cap: 10 live tokens -------------------------------------------------------------------


def test_an_eleventh_live_token_is_refused_with_409(session_client):
    user = session_client.user
    fill_to_the_cap(user)

    response = device_sign_in(APIClient(), user.email)

    assert response.status_code == 409
    assert response.json() == {"detail": TOO_MANY_DEVICES_MESSAGE, "code": TOO_MANY_DEVICES_CODE}
    assert DeviceToken.objects.filter(user=user).count() == MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT


def test_the_cap_clears_the_failure_counter_as_a_success_does(employee):
    """The 409 is given only to the right password on an account that is not locked, so it is a
    success for the lockout: the counter and a lock that has expired are cleared."""
    fill_to_the_cap(employee)
    lock(employee, remaining=-datetime.timedelta(seconds=1), attempts=LOCKOUT_THRESHOLD)

    assert device_sign_in(APIClient(), employee.email).status_code == 409
    assert counters(employee) == (0, None)


def test_a_wrong_password_at_the_cap_is_the_ordinary_401_and_is_counted(employee):
    fill_to_the_cap(employee)
    response = device_sign_in(APIClient(), employee.email, "wrong password")
    assert response.status_code == 401
    assert response.json() == INVALID
    assert counters(employee)[0] == 1


def test_a_locked_account_at_the_cap_is_the_locks_403_not_the_caps_409(employee):
    fill_to_the_cap(employee)
    lock(employee)
    response = device_sign_in(APIClient(), employee.email)
    assert response.status_code == 403
    assert response.json()["code"] == "account_locked"


def test_an_unknown_address_is_never_the_caps_409(employee):
    fill_to_the_cap(employee)
    assert device_sign_in(APIClient(), "nobody@example.com").status_code == 401


def test_dead_tokens_are_deleted_before_the_live_ones_are_counted(employee):
    """Nine live tokens and two dead ones, one idle for 90 days and one past 365: the sign-in deletes
    the two, counts nine, and issues the tenth."""
    fill_to_the_cap(employee, MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT - 1)
    idle, _ = make_token(employee, "Idle test phone", age=DEVICE_TOKEN_IDLE_LIFETIME)
    old, _ = make_token(employee, "Old test phone")
    DeviceToken.objects.filter(pk=old.pk).update(created_at=timezone.now() - datetime.timedelta(days=365))

    assert device_sign_in(APIClient(), employee.email).status_code == 201

    names = set(DeviceToken.objects.filter(user=employee).values_list("name", flat=True))
    assert len(names) == MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT
    assert {"Idle test phone", "Old test phone"}.isdisjoint(names)


def test_a_password_change_does_not_fill_the_cap(employee):
    """Ten tokens, then a password change, which ends all ten (ruling 6): the next sign-in, with the
    new password, deletes them and is the only token left."""
    fill_to_the_cap(employee)
    employee.set_password(NEW_PASSWORD)
    employee.save(update_fields=["password"])

    response = device_sign_in(APIClient(), employee.email, NEW_PASSWORD)

    assert response.status_code == 201
    assert list(DeviceToken.objects.filter(user=employee).values_list("id", flat=True)) == [
        DeviceToken.objects.get(pk=response.json()["device"]["id"]).pk
    ]


def test_another_accounts_tokens_do_not_count(employee, administrator):
    fill_to_the_cap(administrator)
    assert device_sign_in(APIClient(), employee.email).status_code == 201


# --- The third constraint: the password must still be the one verified --------------------------


def change_the_password_after_authenticate(monkeypatch, user):
    """Patch ``apps.api.views.authenticate``, which both sign-in routes call, so that once the real
    one has verified the password, the password is changed and committed (the test's own
    transaction: the next read, under the row lock, sees it). Returns the list of the addresses it
    held, so a test can show the request reached it."""
    real_authenticate = views.authenticate
    held = []

    def authenticate_then_change_the_password(request=None, **credentials):
        verified = real_authenticate(request, **credentials)
        held.append(credentials["username"])
        User.objects.filter(pk=user.pk).update(password=make_password(NEW_PASSWORD))
        return verified

    monkeypatch.setattr(views, "authenticate", authenticate_then_change_the_password)
    return held


def test_a_password_changed_after_it_was_checked_issues_nothing(monkeypatch, employee):
    """The right password, verified, and then a change committed before the row lock: no token, the
    ordinary 401 byte for byte, and nothing counted or cleared, so neither the count nor a lock that
    had expired moves. The concurrent version, with the change made through its route by another
    request, is in test_cr06_sign_in_concurrency.py."""
    lock(employee, remaining=-datetime.timedelta(seconds=1), attempts=LOCKOUT_THRESHOLD - 1)
    before = counters(employee)
    unknown = device_sign_in(APIClient(), "nobody@example.com").content
    held = change_the_password_after_authenticate(monkeypatch, employee)

    response = device_sign_in(APIClient(), employee.email)

    assert held == [employee.email]
    assert response.status_code == 401
    assert response.content == unknown
    assert counters(employee) == before
    assert not DeviceToken.objects.exists()


# --- A sign-in that upgrades the stored hash ----------------------------------------------------


def test_a_device_sign_in_that_upgrades_the_stored_hash_issues_a_token_that_works(employee):
    """A password stored under an older hasher is rehashed by ``authenticate()`` itself, which saves
    the new hash before the row lock is taken. The token's fingerprint is the new hash's, which is
    the row's, so the token works."""
    User.objects.filter(pk=employee.pk).update(password=make_password(PASSWORD, hasher="pbkdf2_sha256"))

    response = device_sign_in(APIClient(), employee.email)

    assert response.status_code == 201
    employee.refresh_from_db()
    assert employee.password.startswith("bcrypt_sha256$")
    device = DeviceToken.objects.get()
    assert device.password_fingerprint == password_fingerprint(employee.password)
    assert token_client(response.json()["token"]).post(REVOKE_URL).status_code == 204


# --- sensitive_variables ---------------------------------------------------------------------------


def frame_values(exception, module_suffixes):
    """Every variable's value, as Django's error report renders it, in the frames of the named
    modules: the report built from the exception's own traceback, as an error email or a logging
    integration would build it."""
    values = []
    reporter = ExceptionReporter(None, type(exception), exception, exception.__traceback__)
    for frame in reporter.get_traceback_frames():
        if frame["filename"].replace("\\", "/").endswith(module_suffixes):
            values.extend(str(value) for _, value in frame["vars"])
    return values


OUR_SIGN_IN_FRAMES = ("apps/api/application_devices.py", "apps/api/views.py", "apps/applications/device_tokens.py")
KNOWN_TOKEN = "K" * TOKEN_CHARACTERS


def fail_inside_issue(monkeypatch):
    def refuse(**fields):
        raise RuntimeError("the row could not be written")

    monkeypatch.setattr(device_tokens.secrets, "token_urlsafe", lambda size: KNOWN_TOKEN)
    monkeypatch.setattr(DeviceToken.objects, "create", refuse)


def test_an_error_report_shows_neither_the_password_nor_the_token(employee, monkeypatch, settings):
    """With DEBUG off, an error raised while the token is being stored leaves the handler, the shared
    decision and the issuing in the traceback. Django's report shows none of their variables: the
    password, the token and the device name are all cleansed."""
    settings.DEBUG = False
    fail_inside_issue(monkeypatch)
    with pytest.raises(RuntimeError) as raised:
        device_sign_in(APIClient(), employee.email, device_name="Secret test phone")

    values = frame_values(raised.value, OUR_SIGN_IN_FRAMES)
    assert values  # the frames were found
    assert not [value for value in values if PASSWORD in value or KNOWN_TOKEN in value or "Secret test phone" in value]


def test_with_debug_on_the_report_would_show_them(employee, monkeypatch, settings):
    """The negative control, and the limit of ``sensitive_variables``: Django's filter is off while
    DEBUG is on, so the same report then shows the password in the shared decision's frame."""
    settings.DEBUG = True
    fail_inside_issue(monkeypatch)
    with pytest.raises(RuntimeError) as raised:
        device_sign_in(APIClient(), employee.email)

    assert any(PASSWORD in value for value in frame_values(raised.value, OUR_SIGN_IN_FRAMES))
