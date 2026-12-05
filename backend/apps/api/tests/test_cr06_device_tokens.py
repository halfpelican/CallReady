"""CallReady CR-06 (S2-4; C-02, "Addition, S2-4"): presenting a device token, and the routes that
manage tokens.

- **Presenting a token:** ``Authorization: Bearer`` only, the scheme in any case. One 401, naming
  the Bearer scheme, for a value that is revoked, unknown, malformed, not ASCII or dead; a token sent
  any other way is not read at all. A token is its user and nothing more, read on each request, so
  a role changed between two requests decides the second. A lock stops new sign-ins, not a phone
  already signed in.
- **The two lifetimes and the hourly write** (rulings 4 and 5, the fourth constraint), at their
  boundaries, with the clock the authenticator reads held still.
- **Ruling 6 by every path:** the change route, the reset route, ``manage.py changepassword``,
  ``set_unusable_password()``, and a web sign-in that upgrades the stored hash.
- **The routes:** the phone's self-revoke deletes only the calling token; the web app's device list
  and revoke are owner only from both roles, CSRF-checked and throttled, with the list's exact keys.

That a token opens no other route, and that the token routes refuse a session, are
``test_configuration.py``'s (the first constraint). Every name and address is invented.
"""

import datetime
import io
import uuid

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.password_reset import token_generator
from apps.api.application_devices import DEVICE_NOT_FOUND_MESSAGE
from apps.api.permissions import HasRolePermission
from apps.api.tests.cr06_routes import (
    DEVICES_URL,
    REVOKE_URL,
    device_sign_in,
    device_url,
    make_token,
    token_client,
    web_login,
)
from apps.applications import device_tokens
from apps.applications.device_tokens import (
    DEVICE_TOKEN_REFUSED_MESSAGE,
    DeviceTokenAuthentication,
    password_fingerprint,
    token_hash,
)
from apps.applications.models import DeviceToken
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    DEVICE_THROTTLE_RATE,
    DEVICE_TOKEN_IDLE_LIFETIME,
    DEVICE_TOKEN_MAXIMUM_LIFETIME,
    DEVICE_TOKEN_USE_RECORD_INTERVAL,
    LOCKOUT_DURATION,
    LOCKOUT_THRESHOLD,
    MANAGE_ROLES_PERMISSION,
)
from conftest import PASSWORD

User = get_user_model()

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "Fresh-Lantern-42-Orbit"  # passes AUTH_PASSWORD_VALIDATORS for both fixtures' users
NOT_PROVIDED = {"detail": "Authentication credentials were not provided."}
REFUSED = {"detail": DEVICE_TOKEN_REFUSED_MESSAGE}
SECOND = datetime.timedelta(seconds=1)


class HeldClock:
    """The clock ``device_tokens`` reads, held at one instant so a boundary is exact."""

    def __init__(self, now):
        self.current = now

    def now(self):
        return self.current


@pytest.fixture
def clock(monkeypatch):
    held = HeldClock(timezone.now())
    monkeypatch.setattr(device_tokens, "timezone", held)
    return held


def authenticate(header):
    """What DRF does with a request's ``Authorization`` header on a token route: the authenticator,
    on a real request. Returns ``(user, token)`` or ``None``; raises ``AuthenticationFailed``."""
    request = Request(APIRequestFactory().get("/", HTTP_AUTHORIZATION=header))
    return DeviceTokenAuthentication().authenticate(request)


def stored(device):
    return DeviceToken.objects.get(pk=device.pk)


def assert_refused(response, body=REFUSED):
    assert response.status_code == 401, response.content
    assert response["WWW-Authenticate"] == "Bearer"
    assert response.json() == body


# --- Presenting a token ------------------------------------------------------------------------------


def test_a_live_token_signs_the_phone_out_from_either_role(session_client):
    device, token = make_token(session_client.user)
    response = token_client(token).post(REVOKE_URL)
    assert response.status_code == 204
    assert not DeviceToken.objects.filter(pk=device.pk).exists()
    assert_refused(token_client(token).post(REVOKE_URL))  # the next request is the 401


@pytest.mark.parametrize("scheme", ["Bearer", "bearer", "BEARER", "bEaReR"])
def test_the_scheme_is_matched_in_any_case(employee, scheme):
    _, token = make_token(employee)
    assert APIClient().post(REVOKE_URL, HTTP_AUTHORIZATION=f"{scheme} {token}").status_code == 204


def malformed_values(token):
    return {
        "unknown": "A" * len(token),
        "one character short": token[:-1],
        "one character long": token + "A",
        "a character outside the alphabet": token[:-1] + "!",
        "padded": token + "=",
        "not ASCII": token[:-1] + "é",  # a Latin-1 byte, as a WSGI header can carry
        "two values": f"{token} {token}",
        "no value": "",
    }


@pytest.mark.parametrize(
    "case",
    ["unknown", "one character short", "one character long", "a character outside the alphabet",
     "padded", "not ASCII", "two values", "no value"],
)
def test_a_bearer_value_that_is_not_a_token_is_the_one_401(employee, case):
    device, token = make_token(employee)
    response = APIClient().post(REVOKE_URL, HTTP_AUTHORIZATION=f"Bearer {malformed_values(token)[case]}")
    assert_refused(response)
    assert DeviceToken.objects.filter(pk=device.pk).exists()


def test_a_revoked_token_is_the_one_401(employee):
    device, token = make_token(employee)
    device.delete()
    assert_refused(token_client(token).post(REVOKE_URL))


@pytest.mark.parametrize(
    "send",
    [
        lambda client, token: client.post(REVOKE_URL),
        lambda client, token: client.post(REVOKE_URL, HTTP_AUTHORIZATION=f"Basic {token}"),
        lambda client, token: client.post(REVOKE_URL, HTTP_AUTHORIZATION=f"Token {token}"),
        lambda client, token: client.post(f"{REVOKE_URL}?token={token}"),
        lambda client, token: client.post(f"{REVOKE_URL}?access_token={token}"),
        lambda client, token: client.post(REVOKE_URL, {"token": token}, format="json"),
        lambda client, token: client.post(REVOKE_URL, HTTP_X_DEVICE_TOKEN=token),
    ],
    ids=["no header", "basic scheme", "token scheme", "query string", "access_token query",
         "body", "another header"],
)
def test_a_token_sent_any_other_way_is_not_read(employee, send):
    """No credentials at all, as far as the route is concerned: DRF's 401, naming the Bearer
    scheme, and the token is still there."""
    device, token = make_token(employee)
    response = send(APIClient(), token)
    assert_refused(response, NOT_PROVIDED)
    assert DeviceToken.objects.filter(pk=device.pk).exists()


def test_a_token_in_a_cookie_is_not_read(employee):
    device, token = make_token(employee)
    client = APIClient()
    client.cookies["token"] = token
    assert_refused(client.post(REVOKE_URL), NOT_PROVIDED)
    assert DeviceToken.objects.filter(pk=device.pk).exists()


def test_a_token_authenticates_as_its_user_with_the_token_as_auth(session_client):
    device, token = make_token(session_client.user)
    user, auth = authenticate(f"Bearer {token}")
    assert user.pk == session_client.user.pk
    assert user.role.role_name == session_client.role_name
    assert auth.pk == device.pk


def test_another_scheme_is_not_this_authenticators(employee):
    _, token = make_token(employee)
    assert authenticate(f"Basic {token}") is None
    assert authenticate("") is None


def test_a_role_changed_between_two_token_requests_decides_the_second(employee, administrator_role, employee_role):
    """The user, and their role, are loaded with the token on each request, so a promotion or a
    demotion between two requests decides the second: the token carries its owner's permissions and
    nothing more (C-15)."""
    _, token = make_token(employee)
    holds_manage_roles = HasRolePermission.for_code(MANAGE_ROLES_PERMISSION)()

    def permitted():
        user, _ = authenticate(f"Bearer {token}")
        request = APIRequestFactory().get("/")
        request.user = user
        return user.role.role_name, holds_manage_roles.has_permission(request, view=None)

    assert permitted() == (APPLICANT_ROLE_NAME, False)
    User.objects.filter(pk=employee.pk).update(role=administrator_role)
    assert permitted() == (ADMINISTRATOR_ROLE_NAME, True)
    User.objects.filter(pk=employee.pk).update(role=employee_role)
    assert permitted() == (APPLICANT_ROLE_NAME, False)


def test_a_locked_accounts_existing_token_still_works(employee):
    """FR-02's lock stops new sign-ins, on both routes, and nothing else (C-02's design)."""
    device, token = make_token(employee)
    employee.failed_attempts = LOCKOUT_THRESHOLD
    employee.locked_until = timezone.now() + LOCKOUT_DURATION
    employee.save(update_fields=["failed_attempts", "locked_until"])

    assert device_sign_in(APIClient(), employee.email).status_code == 403
    assert authenticate(f"Bearer {token}")[1].pk == device.pk
    assert token_client(token).post(REVOKE_URL).status_code == 204


# --- The two lifetimes and the hourly write (rulings 4 and 5; the fourth constraint) ---------------


def test_a_token_idle_for_ninety_days_less_a_second_works_and_its_use_is_recorded(employee, clock):
    device, token = make_token(employee, now=clock.current, age=DEVICE_TOKEN_IDLE_LIFETIME - SECOND)
    assert authenticate(f"Bearer {token}")[1].pk == device.pk
    assert stored(device).last_used_at == clock.current


def test_a_token_idle_for_ninety_days_is_refused_and_nothing_is_written(employee, clock):
    device, token = make_token(employee, now=clock.current, age=DEVICE_TOKEN_IDLE_LIFETIME)
    with pytest.raises(AuthenticationFailed):
        authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == device.last_used_at
    assert_refused(token_client(token).post(REVOKE_URL))  # through the route too
    assert DeviceToken.objects.filter(pk=device.pk).exists()


def test_a_token_365_days_old_less_a_second_works_however_recently_it_was_used(employee, clock):
    device, token = make_token(employee, now=clock.current, age=DEVICE_TOKEN_MAXIMUM_LIFETIME - SECOND)
    DeviceToken.objects.filter(pk=device.pk).update(last_used_at=clock.current - datetime.timedelta(days=2))
    assert authenticate(f"Bearer {token}")[1].pk == device.pk
    assert stored(device).last_used_at == clock.current


def test_a_token_365_days_old_is_refused_however_recently_it_was_used(employee, clock):
    device, token = make_token(employee, now=clock.current, age=DEVICE_TOKEN_MAXIMUM_LIFETIME)
    used = clock.current - datetime.timedelta(days=2)
    DeviceToken.objects.filter(pk=device.pk).update(last_used_at=used)
    with pytest.raises(AuthenticationFailed):
        authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == used


def test_a_use_within_the_hour_writes_nothing_and_a_use_an_hour_on_writes_once(employee, clock):
    device, token = make_token(employee, now=clock.current)
    issued = clock.current

    clock.current = issued + DEVICE_TOKEN_USE_RECORD_INTERVAL - SECOND
    authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == issued

    clock.current = issued + DEVICE_TOKEN_USE_RECORD_INTERVAL
    authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == clock.current

    written = clock.current
    clock.current = written + datetime.timedelta(minutes=30)
    authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == written


def test_last_used_never_moves_backwards(employee, clock):
    """A stored time ahead of this process's clock, another process's clock having run fast: the
    token works, and its last use is not moved back."""
    device, token = make_token(employee, now=clock.current)
    ahead = clock.current + datetime.timedelta(hours=3)
    DeviceToken.objects.filter(pk=device.pk).update(last_used_at=ahead)
    authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == ahead


def test_a_token_refused_for_its_password_writes_nothing(employee, clock):
    device, token = make_token(employee, now=clock.current, age=2 * DEVICE_TOKEN_USE_RECORD_INTERVAL)
    employee.set_password(NEW_PASSWORD)
    employee.save(update_fields=["password"])
    with pytest.raises(AuthenticationFailed):
        authenticate(f"Bearer {token}")
    assert stored(device).last_used_at == device.last_used_at


# --- Ruling 6: changing or resetting the password ends every token ---------------------------------


def assert_every_token_ended(user, tokens):
    for token in tokens:
        assert_refused(token_client(token).post(REVOKE_URL))
    session = APIClient()
    session.force_login(User.objects.get(pk=user.pk))
    assert {entry["valid"] for entry in session.get(DEVICES_URL).json()} == {False}


def two_tokens(user):
    return [make_token(user)[1], make_token(user, "Second test phone")[1]]


def test_the_change_route_ends_every_token(session_client):
    user = session_client.user
    tokens = two_tokens(user)
    response = session_client.client.post(
        "/api/auth/change-password",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD}, format="json",
    )
    assert response.status_code == 200
    assert_every_token_ended(user, tokens)
    # A sign-in with the new password issues a token that works.
    token = device_sign_in(APIClient(), user.email, NEW_PASSWORD).json()["token"]
    assert token_client(token).post(REVOKE_URL).status_code == 204


def test_the_reset_route_ends_every_token(employee):
    tokens = two_tokens(employee)
    response = APIClient().post(
        "/api/auth/password-reset/confirm",
        {"uid": urlsafe_base64_encode(force_bytes(employee.pk)),
         "token": token_generator.make_token(employee), "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 200
    assert_every_token_ended(employee, tokens)


def test_manage_py_changepassword_ends_every_token(employee, monkeypatch):
    tokens = two_tokens(employee)
    monkeypatch.setattr("getpass.getpass", lambda prompt="Password: ", stream=None: NEW_PASSWORD)
    call_command("changepassword", employee.email, stdout=io.StringIO())
    employee.refresh_from_db()
    assert employee.check_password(NEW_PASSWORD)
    assert_every_token_ended(employee, tokens)


def test_retiring_an_account_with_an_unusable_password_ends_every_token(employee):
    """D-89's retirement. The new hash already fails the fingerprint; ``is_live`` also refuses any
    token on an account whose password is unusable, so a token whose fingerprint is of the unusable
    hash itself, which no sign-in could have issued, is dead too."""
    tokens = two_tokens(employee)
    employee.set_unusable_password()
    employee.save(update_fields=["password"])
    for token in tokens:
        assert_refused(token_client(token).post(REVOKE_URL))
    _, matching = make_token(User.objects.get(pk=employee.pk), "Fingerprint of the unusable hash")
    assert_refused(token_client(matching).post(REVOKE_URL))


def test_a_web_sign_in_that_upgrades_the_stored_hash_ends_every_token(employee, settings):
    """Documented in C-02's design: a sign-in that changes how the password is stored ends the
    tokens, as it ends the account's other sessions. Over-cautious, not unsafe. Here the preferred
    hasher changes, and the next web sign-in rehashes the same password."""
    tokens = two_tokens(employee)
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    ]
    assert web_login(APIClient(), employee.email).status_code == 200
    employee.refresh_from_db()
    assert employee.password.startswith("pbkdf2_sha256$")
    for token in tokens:
        assert_refused(token_client(token).post(REVOKE_URL))


def test_a_password_set_to_the_same_password_still_ends_every_token(employee):
    """bcrypt salts every hash, so even the same password stored again is a new hash."""
    tokens = two_tokens(employee)
    employee.set_password(PASSWORD)
    employee.save(update_fields=["password"])
    for token in tokens:
        assert_refused(token_client(token).post(REVOKE_URL))


# --- The phone's self-revoke ----------------------------------------------------------------------


def test_the_self_revoke_deletes_only_the_calling_token_and_ignores_an_id_in_the_body(session_client):
    user = session_client.user
    calling, calling_token = make_token(user)
    other, other_token = make_token(user, "Second test phone")
    elsewhere, _ = make_token(User.objects.create_user("other.owner@example.com", PASSWORD, name="Olive Other"))

    response = token_client(calling_token).post(
        REVOKE_URL, {"id": str(other.pk), "device_id": str(elsewhere.pk)}, format="json"
    )

    assert response.status_code == 204
    assert set(DeviceToken.objects.values_list("pk", flat=True)) == {other.pk, elsewhere.pk}
    assert token_client(other_token).post(REVOKE_URL).status_code == 204


def test_the_self_revoke_never_reads_the_body(employee):
    _, token = make_token(employee)
    response = token_client(token).post(REVOKE_URL, data="not json", content_type="text/plain")
    assert response.status_code == 204


# --- The web app's device list --------------------------------------------------------------------

DEVICE_KEYS = {"id", "name", "created_at", "last_used_at", "valid"}


def test_the_list_is_the_callers_own_devices_with_exactly_five_keys(session_client, employee, administrator):
    user = session_client.user
    other = administrator if user.pk == employee.pk else employee
    older, older_token = make_token(user, "Older test phone", age=datetime.timedelta(days=3))
    dead, _ = make_token(user, "Idle test phone", age=DEVICE_TOKEN_IDLE_LIFETIME + datetime.timedelta(days=1))
    newer, newer_token = make_token(user, "Newer test phone")
    make_token(other, "Someone else's phone")

    response = session_client.client.get(DEVICES_URL)

    assert response.status_code == 200
    body = response.json()
    assert all(set(entry) == DEVICE_KEYS for entry in body)
    assert [(entry["id"], entry["name"], entry["valid"]) for entry in body] == [
        (str(newer.pk), "Newer test phone", True),
        (str(older.pk), "Older test phone", True),
        (str(dead.pk), "Idle test phone", False),
    ]
    text = response.content.decode()
    for secret in (newer_token, older_token, newer.token_hash, newer.password_fingerprint):
        assert secret not in text


def test_the_list_is_empty_for_an_account_with_no_devices(session_client):
    assert session_client.client.get(DEVICES_URL).json() == []


# --- The web app's revoke of one device --------------------------------------------------------------


def test_deleting_ones_own_device_ends_its_token(session_client):
    device, token = make_token(session_client.user)
    response = session_client.client.delete(device_url(device.pk))
    assert response.status_code == 204
    assert not DeviceToken.objects.filter(pk=device.pk).exists()
    assert_refused(token_client(token).post(REVOKE_URL))


def test_another_users_device_is_the_same_404_as_an_unknown_id(session_client, employee, administrator):
    other = administrator if session_client.user.pk == employee.pk else employee
    theirs, their_token = make_token(other)

    someone_elses = session_client.client.delete(device_url(theirs.pk))
    unknown = session_client.client.delete(device_url(uuid.uuid4()))

    assert someone_elses.status_code == unknown.status_code == 404
    assert someone_elses.content == unknown.content
    assert someone_elses.json() == {"detail": DEVICE_NOT_FOUND_MESSAGE}
    assert DeviceToken.objects.filter(pk=theirs.pk).exists()
    assert token_client(their_token).post(REVOKE_URL).status_code == 204


def test_the_delete_is_csrf_checked(session_client):
    device, _ = make_token(session_client.user)
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(session_client.user)

    refused = client.delete(device_url(device.pk))
    assert refused.status_code == 403
    assert "CSRF" in refused.json()["detail"]
    assert DeviceToken.objects.filter(pk=device.pk).exists()

    csrf_token = client.get("/api/auth/me").cookies["csrftoken"].value
    assert client.delete(device_url(device.pk), HTTP_X_CSRFTOKEN=csrf_token).status_code == 204


def test_the_delete_is_throttled_per_user(session_client, employee, administrator):
    """DEVICE_THROTTLE_RATE, refused requests included; past it even one's own device is the 429 and
    stays. Another user's budget is their own."""
    limit = ScopedRateThrottle().parse_rate(DEVICE_THROTTLE_RATE)[0]
    device, _ = make_token(session_client.user)
    for number in range(limit):
        assert session_client.client.delete(device_url(uuid.uuid4())).status_code == 404, number

    throttled = session_client.client.delete(device_url(device.pk))
    assert throttled.status_code == 429
    assert int(throttled["Retry-After"]) > 0
    assert DeviceToken.objects.filter(pk=device.pk).exists()

    other = administrator if session_client.user.pk == employee.pk else employee
    theirs, _ = make_token(other)
    other_client = APIClient()
    other_client.force_login(other)
    assert other_client.delete(device_url(theirs.pk)).status_code == 204


def test_the_list_and_delete_refuse_a_token(employee):
    device, token = make_token(employee)
    for response in (token_client(token).get(DEVICES_URL), token_client(token).delete(device_url(device.pk))):
        assert response.status_code == 401
        assert response["WWW-Authenticate"] == "Session"
    assert DeviceToken.objects.filter(pk=device.pk).exists()


# --- What is stored, and how it is looked up ---------------------------------------------------------


def test_a_token_is_found_by_its_hash_and_only_the_hash_is_stored(employee):
    device, token = make_token(employee)
    assert device.token_hash == token_hash(token)
    assert device.password_fingerprint == password_fingerprint(employee.password)
    assert not DeviceToken.objects.filter(token_hash=token).exists()
    assert str(device) == device.name


# --- sensitive_variables ------------------------------------------------------------------------------


def test_an_error_report_from_the_authenticator_shows_no_token(employee, monkeypatch, settings):
    """With DEBUG off, an error raised once the token has been read leaves the authenticator in the
    traceback; Django's report shows none of its variables."""
    from django.views.debug import ExceptionReporter

    settings.DEBUG = False
    _, token = make_token(employee)

    def fail(token_row, now):
        raise RuntimeError("the clock is unavailable")

    monkeypatch.setattr(device_tokens, "is_live", fail)
    with pytest.raises(RuntimeError) as raised:
        token_client(token).post(REVOKE_URL)

    exception = raised.value
    frames = [
        frame for frame in ExceptionReporter(None, type(exception), exception, exception.__traceback__).get_traceback_frames()
        if frame["filename"].replace("\\", "/").endswith("apps/applications/device_tokens.py")
    ]
    assert frames
    assert not [value for frame in frames for _, value in frame["vars"] if token in str(value)]
