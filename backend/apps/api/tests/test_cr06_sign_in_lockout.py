"""CallReady CR-06 (S2-4; C-02 rulings 1 and 7): the web login and the device sign-in share one
credential and lockout decision, ``LoginView.decide_credentials``.

``test_login.py``'s lockout and enumeration cases, unchanged there, are run here over both routes
(``SIGN_IN_ROUTES``): the generic 401 for an unknown address and a wrong password; the 403 only for
the right password on a locked account and under the notice ceiling; no extension during a lock;
the count, the lock and its LoginAttempts row; an unknown address writes nothing. Then the two
routes against each other: each refusal is byte for byte the other route's for the same cause, and
one failure counter serves both, so neither is a way around the other's lock. The concurrent cases
are ``test_cr06_sign_in_concurrency.py``'s.

Every address is invented (the root CLAUDE.md allows no real personal data).
"""

import datetime

import pytest
from django.conf import settings
from django.contrib.auth import SESSION_KEY, get_user_model
from django.contrib.sessions.models import Session
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import LoginAttempt
from apps.api.tests.cr06_routes import SIGN_IN_ROUTES, device_sign_in, web_login
from apps.api.views import ACCOUNT_LOCKED_CODE, ACCOUNT_LOCKED_MESSAGE
from apps.applications.models import DeviceToken
from apps.core.constants import (
    LOCKOUT_DURATION,
    LOCKOUT_NOTICE_CEILING,
    LOCKOUT_THRESHOLD,
    LOGIN_ATTEMPT_LOCKOUT,
)
from conftest import PASSWORD

User = get_user_model()

pytestmark = pytest.mark.django_db

INVALID = {"detail": "Invalid email or password."}
WRONG = "wrong password"
ROUTES = sorted(SIGN_IN_ROUTES)


@pytest.fixture(params=ROUTES)
def sign_in(request):
    """One route that takes a password, by name; each test below runs on both."""
    return SIGN_IN_ROUTES[request.param]


def lock(user, remaining=LOCKOUT_DURATION):
    user.failed_attempts = LOCKOUT_THRESHOLD
    user.locked_until = timezone.now() + remaining
    user.save(update_fields=["failed_attempts", "locked_until"])
    return user


def nothing_issued(user) -> bool:
    """Neither route signed ``user`` in: no device token, and no ``django_session`` row, decoded,
    signs them in."""
    signed_in = any(
        session.get_decoded().get(SESSION_KEY) == str(user.pk) for session in Session.objects.all()
    )
    return not signed_in and not DeviceToken.objects.filter(user=user).exists()


# --- 401: one message, whichever half of the credential is wrong --------------------------------


def test_an_unknown_address_is_the_generic_401(sign_in, employee):
    response = sign_in(APIClient(), "nobody@example.com")
    assert response.status_code == 401
    assert response.json() == INVALID


def test_a_wrong_password_is_the_same_401_and_is_counted(sign_in, employee):
    response = sign_in(APIClient(), employee.email, WRONG)
    assert response.status_code == 401
    assert response.json() == INVALID
    employee.refresh_from_db()
    assert (employee.failed_attempts, employee.locked_until) == (1, None)
    assert nothing_issued(employee)


def test_an_unknown_address_writes_nothing(sign_in, employee):
    users = User.objects.count()
    sign_in(APIClient(), "nobody@example.com", WRONG)
    employee.refresh_from_db()
    assert employee.failed_attempts == 0
    assert User.objects.count() == users
    assert not LoginAttempt.objects.exists()
    assert not DeviceToken.objects.exists()


def test_an_unknown_address_is_never_403(sign_in, employee):
    for _ in range(LOCKOUT_THRESHOLD + 1):
        assert sign_in(APIClient(), "nobody@example.com", WRONG).status_code == 401


# --- The lock ------------------------------------------------------------------------------------


def test_the_threshold_failure_locks_the_account_and_records_it(sign_in, employee):
    employee.failed_attempts = LOCKOUT_THRESHOLD - 1
    employee.save(update_fields=["failed_attempts"])

    before = timezone.now()
    assert sign_in(APIClient(), employee.email, WRONG).status_code == 401
    after = timezone.now()

    employee.refresh_from_db()
    assert employee.failed_attempts == LOCKOUT_THRESHOLD
    assert before + LOCKOUT_DURATION <= employee.locked_until <= after + LOCKOUT_DURATION
    record = LoginAttempt.objects.get()
    assert (record.event, record.attempted_email, record.user_id, record.success, record.locked_until) == (
        LOGIN_ATTEMPT_LOCKOUT, employee.email, employee.pk, False, employee.locked_until,
    )
    assert record.source_ip == "127.0.0.1"


def test_five_consecutive_failures_then_the_right_password_is_403(sign_in, employee):
    for attempt in range(LOCKOUT_THRESHOLD):
        assert sign_in(APIClient(), employee.email, WRONG).status_code == 401, attempt
    response = sign_in(APIClient(), employee.email)
    assert response.status_code == 403
    assert nothing_issued(employee)


def test_a_locked_account_with_the_right_password_is_403_and_issues_nothing(sign_in, employee):
    lock(employee)
    response = sign_in(APIClient(), employee.email)
    assert response.status_code == 403
    body = response.json()
    assert body == {"detail": ACCOUNT_LOCKED_MESSAGE, "code": ACCOUNT_LOCKED_CODE, "retry_after": body["retry_after"]}
    assert 1 <= body["retry_after"] <= LOCKOUT_DURATION.total_seconds()
    assert settings.SESSION_COOKIE_NAME not in response.cookies
    assert nothing_issued(employee)


def test_a_locked_account_with_a_wrong_password_is_the_ordinary_401(sign_in, employee):
    lock(employee)
    locked = sign_in(APIClient(), employee.email, WRONG)
    unknown = sign_in(APIClient(), "nobody@example.com", WRONG)
    assert locked.status_code == unknown.status_code == 401
    assert locked.content == unknown.content


def test_an_attempt_during_the_lock_does_not_extend_it(sign_in, employee):
    lock(employee)
    locked_until = employee.locked_until
    sign_in(APIClient(), employee.email)
    sign_in(APIClient(), employee.email, WRONG)
    employee.refresh_from_db()
    assert employee.locked_until == locked_until
    assert employee.failed_attempts == LOCKOUT_THRESHOLD + 2
    assert not LoginAttempt.objects.exists()  # an attempt during a live lock writes no row


def test_past_the_ceiling_the_right_password_is_the_401_too(sign_in, employee):
    lock(employee)
    for _ in range(LOCKOUT_NOTICE_CEILING - LOCKOUT_THRESHOLD):
        assert sign_in(APIClient(), employee.email, WRONG).status_code == 401
    right = sign_in(APIClient(), employee.email)
    wrong = sign_in(APIClient(), employee.email, WRONG)
    assert right.status_code == wrong.status_code == 401
    assert right.content == wrong.content
    assert nothing_issued(employee)


def test_a_sign_in_succeeds_once_the_lock_has_expired_and_clears_it(sign_in, employee):
    lock(employee, remaining=-datetime.timedelta(seconds=1))
    assert sign_in(APIClient(), employee.email).status_code in (200, 201)
    employee.refresh_from_db()
    assert (employee.failed_attempts, employee.locked_until) == (0, None)


def test_an_expired_lock_does_not_re_lock_on_the_next_single_failure(sign_in, employee):
    lock(employee, remaining=-datetime.timedelta(seconds=1))
    assert sign_in(APIClient(), employee.email, WRONG).status_code == 401
    employee.refresh_from_db()
    assert (employee.failed_attempts, employee.locked_until) == (1, None)


def test_a_success_clears_the_count(sign_in, employee):
    employee.failed_attempts = LOCKOUT_THRESHOLD - 1
    employee.save(update_fields=["failed_attempts"])
    assert sign_in(APIClient(), employee.email).status_code in (200, 201)
    employee.refresh_from_db()
    assert employee.failed_attempts == 0


def test_an_administrator_locks_on_the_same_terms(sign_in, administrator):
    for _ in range(LOCKOUT_THRESHOLD):
        sign_in(APIClient(), administrator.email, WRONG)
    assert sign_in(APIClient(), administrator.email).status_code == 403
    assert nothing_issued(administrator)


# --- The two routes against each other -------------------------------------------------------------


def refusals_for(sign_in, user):
    """Every refusal a route gives, one per cause, from a fresh state for each, as response bodies.
    The 403's retry_after depends on the clock, so it is compared separately."""
    bodies = {}
    bodies["unknown address"] = sign_in(APIClient(), "nobody@example.com").content
    bodies["wrong password"] = sign_in(APIClient(), user.email, WRONG).content
    bodies["malformed address"] = sign_in(APIClient(), "not-an-address").content
    lock(user)
    bodies["locked, wrong password"] = sign_in(APIClient(), user.email, WRONG).content
    locked = sign_in(APIClient(), user.email).json()
    bodies["locked, right password"] = {key: value for key, value in locked.items() if key != "retry_after"}
    user.failed_attempts = LOCKOUT_NOTICE_CEILING  # every notice spent; the next attempt passes it
    user.save(update_fields=["failed_attempts"])
    bodies["past the ceiling, right password"] = sign_in(APIClient(), user.email).content
    user.failed_attempts, user.locked_until = 0, None
    user.save(update_fields=["failed_attempts", "locked_until"])
    return bodies


def test_every_refusal_is_byte_identical_on_both_routes(employee, monkeypatch):
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, "auth": "100/min"}
    )
    login = refusals_for(web_login, employee)
    device = refusals_for(device_sign_in, employee)
    assert device == login


def test_the_rate_limits_429_is_the_same_on_both_routes_and_one_budget(employee, monkeypatch):
    """The ``auth`` scope, per client address: spending it on either route closes both."""
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, "auth": "2/min"}
    )
    client = APIClient()
    assert web_login(client, "nobody@example.com").status_code == 401
    assert device_sign_in(client, "nobody@example.com").status_code == 401
    login, device = web_login(client, employee.email), device_sign_in(client, employee.email)
    assert login.status_code == device.status_code == 429
    assert set(login.json()) == set(device.json()) == {"detail"}
    assert nothing_issued(employee)


@pytest.mark.parametrize("first, second", [("login", "device"), ("device", "login")])
def test_one_failure_counter_serves_both_routes(employee, first, second):
    """Failures on either route count toward one lock, and a lock set through one refuses the other:
    the device route is no way around the web login's lockout, nor the reverse."""
    for _ in range(LOCKOUT_THRESHOLD - 2):
        assert SIGN_IN_ROUTES[first](APIClient(), employee.email, WRONG).status_code == 401
    for _ in range(2):
        assert SIGN_IN_ROUTES[second](APIClient(), employee.email, WRONG).status_code == 401
    employee.refresh_from_db()
    assert employee.failed_attempts == LOCKOUT_THRESHOLD
    assert employee.locked_until is not None

    assert SIGN_IN_ROUTES[first](APIClient(), employee.email).status_code == 403
    assert SIGN_IN_ROUTES[second](APIClient(), employee.email).status_code == 403
    assert nothing_issued(employee)


@pytest.mark.parametrize("failing, succeeding", [("login", "device"), ("device", "login")])
def test_a_success_on_one_route_clears_failures_counted_on_the_other(employee, failing, succeeding):
    for _ in range(LOCKOUT_THRESHOLD - 1):
        SIGN_IN_ROUTES[failing](APIClient(), employee.email, WRONG)
    assert SIGN_IN_ROUTES[succeeding](APIClient(), employee.email).status_code in (200, 201)
    employee.refresh_from_db()
    assert employee.failed_attempts == 0
    # The proof: one more failure on the first route does not lock the account.
    SIGN_IN_ROUTES[failing](APIClient(), employee.email, WRONG)
    employee.refresh_from_db()
    assert (employee.failed_attempts, employee.locked_until) == (1, None)


def test_the_lockout_policy_the_server_runs_applies_to_the_device_route(employee, settings):
    """FR-03's .env policy, tightened to three attempts, is read at request time by the one
    decision, so it binds the device route too."""
    settings.LOCKOUT_THRESHOLD = 3
    for _ in range(3):
        assert device_sign_in(APIClient(), employee.email, WRONG).status_code == 401
    assert device_sign_in(APIClient(), employee.email, PASSWORD).status_code == 403
