"""CallReady CR-06 (S2-4; C-02 ruling 7 and the design review's second and third constraints): the
shared credential and lockout decision under concurrency, on both sign-in routes.

``test_login_concurrency.py``'s three cases, unchanged there, are run here on the device route and
across the two routes:

1. five wrong passwords at once leave the account locked, every attempt counted;
2. a right password that has authenticated issues nothing, no token and no session, once a
   concurrent request, on either route, has locked the account;
3. a password verified against one account does not count for another.

Then two of the device route's own:

4. **the third constraint's race:** a password change committed through its route between
   ``authenticate()`` and the row lock leaves no token, and nothing counted;
5. **the cap under the row lock:** two sign-ins at nine live tokens, deciding together, issue one
   token and answer the other ``409``.

**Deterministic, as test_login_concurrency.py is.** Each concurrent request runs in a thread with
its own client and database connection. ``apps.api.views.authenticate``, which both routes call
through ``LoginView.decide_credentials``, is patched with a wrapper that calls the real one and then
holds the request on a barrier or an event, and records that it did, so no test can pass without its
requests reaching the window it means to test. Every wait has a timeout. ``transaction=True``, with
``serialized_rollback`` restoring the seeded roles, because a thread's connection cannot see a test
transaction's rows.
"""

from __future__ import annotations

import threading

import pytest
from django.contrib.auth import SESSION_KEY, get_user_model
from django.contrib.sessions.models import Session
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient

import apps.api.views as views
from apps.api.application_devices import TOO_MANY_DEVICES_CODE
from apps.api.tests.cr06_routes import SIGN_IN_ROUTES, make_token
from apps.api.views import ACCOUNT_LOCKED_CODE, INVALID_CREDENTIALS_MESSAGE
from apps.applications.models import DeviceToken
from apps.core.constants import LOCKOUT_DURATION, LOCKOUT_THRESHOLD, MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT
from conftest import PASSWORD

User = get_user_model()

pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)

WRONG_PASSWORD = "Wrong-Horse-9-Battery"
NEW_PASSWORD = "Fresh-Lantern-42-Orbit"
CONCURRENT_WRONG_PASSWORDS = 5
PATIENCE = 30
ROUTES = sorted(SIGN_IN_ROUTES)


class SignInThread(threading.Thread):
    """One request in a thread of its own, with its own client and database connection, closed when
    the request ends. What the request raised is kept for ``finish``."""

    def __init__(self, name: str, send):
        super().__init__(name=f"sign-in-{name}", daemon=True)
        self.send = send
        self.response = None
        self.error: BaseException | None = None

    def run(self):
        try:
            self.response = self.send(APIClient())
        except BaseException as error:  # re-raised in the test's own thread by finish()
            self.error = error
        finally:
            connections.close_all()


def signing_in(route, email, password):
    return SignInThread(f"{route}-{password[:5]}", lambda client: SIGN_IN_ROUTES[route](client, email, password))


def finish(*threads: SignInThread) -> None:
    started = [thread for thread in threads if thread.ident is not None]
    for thread in started:
        thread.join(PATIENCE)
    stuck = [thread.name for thread in started if thread.is_alive()]
    assert not stuck, f"still running after {PATIENCE}s: {stuck}"
    for thread in started:
        if thread.error is not None:
            raise thread.error


def invalid_credentials_body(route) -> bytes:
    """The 401 an address with no account gets on ``route``, taken before anything is patched."""
    response = SIGN_IN_ROUTES[route](APIClient(), "nobody@example.com", WRONG_PASSWORD)
    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_CREDENTIALS_MESSAGE}
    return response.content


def signed_in_anywhere(user) -> dict:
    """Every way ``user`` could have been signed in: device tokens, and sessions that decode to them."""
    return {
        "device tokens": DeviceToken.objects.filter(user=user).count(),
        "sessions": sum(
            1 for session in Session.objects.all() if session.get_decoded().get(SESSION_KEY) == str(user.pk)
        ),
    }


NOT_SIGNED_IN = {"device tokens": 0, "sessions": 0}


# --- 1 to 3: test_login_concurrency.py's cases, on both routes -------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_concurrent_wrong_passwords_leave_the_lock_in_place(monkeypatch, employee, route):
    employee.failed_attempts = 1
    employee.save(update_fields=["failed_attempts"])
    invalid_credentials = invalid_credentials_body(route)

    real_authenticate = views.authenticate
    everyone_has_authenticated = threading.Barrier(CONCURRENT_WRONG_PASSWORDS)
    held = []

    def authenticate_then_wait_for_the_others(request=None, **credentials):
        user = real_authenticate(request, **credentials)
        held.append(credentials["username"])
        everyone_has_authenticated.wait(PATIENCE)
        return user

    monkeypatch.setattr(views, "authenticate", authenticate_then_wait_for_the_others)
    requests = [signing_in(route, employee.email, WRONG_PASSWORD) for _ in range(CONCURRENT_WRONG_PASSWORDS)]
    before = timezone.now()
    for thread in requests:
        thread.start()
    finish(*requests)
    after = timezone.now()

    assert held == [employee.email] * CONCURRENT_WRONG_PASSWORDS
    assert all(thread.response.status_code == 401 for thread in requests)
    assert all(thread.response.content == invalid_credentials for thread in requests)
    employee.refresh_from_db()
    assert employee.failed_attempts == 1 + CONCURRENT_WRONG_PASSWORDS
    assert before + LOCKOUT_DURATION <= employee.locked_until <= after + LOCKOUT_DURATION
    assert signed_in_anywhere(employee) == NOT_SIGNED_IN


@pytest.mark.parametrize("right_on, wrong_on", [(a, b) for a in ROUTES for b in ROUTES])
def test_a_right_password_issues_nothing_once_a_concurrent_request_has_locked_the_account(
    monkeypatch, employee, right_on, wrong_on
):
    """Request A sends the right password at one failure short of the threshold and is held after
    authenticate(); request B, on either route, sends a wrong one, locks the account and finishes.
    Released, A gets the lock's 403 and nothing: no token, no session. Across the routes too, so the
    shared lock holds whichever door each request used."""
    employee.failed_attempts = LOCKOUT_THRESHOLD - 1
    employee.save(update_fields=["failed_attempts"])

    real_authenticate = views.authenticate
    a_authenticated, b_done = threading.Event(), threading.Event()

    def authenticate_then_hold_the_right_password(request=None, **credentials):
        user = real_authenticate(request, **credentials)
        if credentials["password"] == PASSWORD:  # A; B passes straight through
            a_authenticated.set()
            if not b_done.wait(PATIENCE):
                raise AssertionError(f"request B did not finish within {PATIENCE}s")
        return user

    monkeypatch.setattr(views, "authenticate", authenticate_then_hold_the_right_password)
    a = signing_in(right_on, employee.email, PASSWORD)
    b = signing_in(wrong_on, employee.email, WRONG_PASSWORD)
    a.start()
    try:
        assert a_authenticated.wait(PATIENCE), "request A never got through authenticate()"
        b.start()
        b.join(PATIENCE)
        locked_by_b = User.objects.get(pk=employee.pk)
    finally:
        b_done.set()
        finish(a, b)

    assert b.response.status_code == 401
    assert locked_by_b.locked_until is not None and locked_by_b.locked_until > timezone.now()
    employee.refresh_from_db()
    assert (a.response.status_code, a.response.json().get("code")) == (403, ACCOUNT_LOCKED_CODE)
    assert "token" not in a.response.json()
    assert employee.locked_until == locked_by_b.locked_until  # neither cleared nor extended
    assert employee.failed_attempts == LOCKOUT_THRESHOLD + 1
    assert signed_in_anywhere(employee) == NOT_SIGNED_IN


@pytest.mark.parametrize("route", ROUTES)
def test_a_password_verified_against_another_account_does_not_count(monkeypatch, employee, route):
    former_holder = User.objects.create_user("former-holder@example.com", PASSWORD, name="Fran Former")
    invalid_credentials = invalid_credentials_body(route)

    real_authenticate = views.authenticate
    returned = []

    def authenticate_against_another_account(request=None, **credentials):
        verified = real_authenticate(request, **credentials)
        if credentials["username"] == employee.email:
            former_holder.backend = verified.backend
            verified = former_holder
        returned.append(verified)
        return verified

    monkeypatch.setattr(views, "authenticate", authenticate_against_another_account)
    response = SIGN_IN_ROUTES[route](APIClient(), employee.email, PASSWORD)

    assert returned == [former_holder]
    assert response.status_code == 401
    assert response.content == invalid_credentials
    employee.refresh_from_db()
    assert employee.failed_attempts == 1
    assert signed_in_anywhere(employee) == NOT_SIGNED_IN
    assert signed_in_anywhere(former_holder) == NOT_SIGNED_IN


# --- 4: the third constraint's race -------------------------------------------------------------------


def test_a_password_change_committed_between_the_check_and_the_lock_leaves_no_token(monkeypatch, employee):
    """The device sign-in sends the right password and is held after authenticate() has verified it.
    Meanwhile the account's own session changes the password through POST /api/auth/change-password,
    which commits. Released, the sign-in reads the new hash under the row lock: it issues no token
    and answers the ordinary 401, nothing counted. The new password then signs in."""
    session = APIClient()
    session.force_login(employee)
    invalid_credentials = invalid_credentials_body("device")

    real_authenticate = views.authenticate
    held = []

    def authenticate_then_let_the_password_change(request=None, **credentials):
        user = real_authenticate(request, **credentials)
        held.append(credentials["username"])
        change = SignInThread(
            "change-password",
            lambda client: session.post(
                "/api/auth/change-password",
                {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
                format="json",
            ),
        )
        change.start()
        finish(change)
        assert change.response.status_code == 200, change.response.content
        return user

    monkeypatch.setattr(views, "authenticate", authenticate_then_let_the_password_change)
    response = SIGN_IN_ROUTES["device"](APIClient(), employee.email, PASSWORD)
    monkeypatch.setattr(views, "authenticate", real_authenticate)

    assert held == [employee.email]
    assert response.status_code == 401
    assert response.content == invalid_credentials
    employee.refresh_from_db()
    assert employee.check_password(NEW_PASSWORD)
    assert (employee.failed_attempts, employee.locked_until) == (0, None)
    assert DeviceToken.objects.filter(user=employee).count() == 0

    assert SIGN_IN_ROUTES["device"](APIClient(), employee.email, NEW_PASSWORD).status_code == 201


# --- 5: the cap is counted under the row lock -------------------------------------------------------


def test_two_sign_ins_at_one_place_left_issue_one_token(monkeypatch, employee):
    """Nine live tokens, then two device sign-ins released together once both have authenticated.
    They take turns on the account's row: the first issues the tenth token, the second counts ten
    and is the 409. Without the lock both would count nine and the account would hold eleven."""
    for number in range(MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT - 1):
        make_token(employee, f"Test phone {number}")

    real_authenticate = views.authenticate
    both_have_authenticated = threading.Barrier(2)
    held = []

    def authenticate_then_wait_for_the_other(request=None, **credentials):
        user = real_authenticate(request, **credentials)
        held.append(credentials["username"])
        both_have_authenticated.wait(PATIENCE)
        return user

    monkeypatch.setattr(views, "authenticate", authenticate_then_wait_for_the_other)
    requests = [signing_in("device", employee.email, PASSWORD) for _ in range(2)]
    for thread in requests:
        thread.start()
    finish(*requests)

    assert held == [employee.email] * 2
    assert sorted(thread.response.status_code for thread in requests) == [201, 409]
    refused = next(thread.response for thread in requests if thread.response.status_code == 409)
    assert refused.json()["code"] == TOO_MANY_DEVICES_CODE
    assert DeviceToken.objects.filter(user=employee).count() == MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT
