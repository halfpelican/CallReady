"""``apps/applications/device_tokens.py`` and ``DeviceToken`` (CR-06, S2-4; C-02, "Addition, S2-4").

The routes are ``apps/api/tests/test_cr06_*.py``'s. Here, on the module alone: the rulings' values;
the token's shape and that only its hash is stored; the fingerprint, which does not depend on
``SECRET_KEY``; ``is_live`` at each of its four boundaries, judged with an exact ``now``;
``record_use``, at most once an interval and never backwards; ``delete_dead_tokens``, which judges
against the row it is given; and the table's own rules: a token goes with its user, and both times
are required.
"""

import datetime
import hashlib
import secrets

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.applications.device_tokens import (
    TOKEN_BYTES,
    TOKEN_CHARACTERS,
    TOKEN_SHAPE,
    delete_dead_tokens,
    fingerprint_is_current,
    is_live,
    issue_device_token,
    password_fingerprint,
    record_use,
    token_hash,
)
from apps.applications.models import DeviceToken
from apps.core.constants import (
    DEVICE_NAME_MAX_LENGTH,
    DEVICE_THROTTLE_RATE,
    DEVICE_TOKEN_IDLE_LIFETIME,
    DEVICE_TOKEN_MAXIMUM_LIFETIME,
    DEVICE_TOKEN_USE_RECORD_INTERVAL,
    MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT,
)
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

MICROSECOND = datetime.timedelta(microseconds=1)
NOW = timezone.now()


def issue(user, *, at=NOW, name="Test phone"):
    return issue_device_token(user, name, now=at)


def test_the_values_are_the_rulings():
    assert DEVICE_TOKEN_IDLE_LIFETIME == datetime.timedelta(days=90)  # ruling 4
    assert DEVICE_TOKEN_MAXIMUM_LIFETIME == datetime.timedelta(days=365)  # ruling 5
    assert DEVICE_TOKEN_USE_RECORD_INTERVAL == datetime.timedelta(hours=1)  # the fourth constraint
    assert MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT == 10  # C-02's design
    assert DEVICE_NAME_MAX_LENGTH == 100  # the S2-4 brief
    assert DEVICE_THROTTLE_RATE == "30/min"  # the build's


def test_a_token_is_32_random_bytes_written_as_43_url_safe_characters():
    assert TOKEN_BYTES == 32
    assert len(secrets.token_urlsafe(TOKEN_BYTES)) == TOKEN_CHARACTERS == 43
    assert TOKEN_SHAPE.fullmatch(secrets.token_urlsafe(TOKEN_BYTES))


def test_issuing_stores_the_hash_the_fingerprint_and_two_equal_times(employee):
    device, token = issue(employee)
    row = DeviceToken.objects.get(pk=device.pk)
    assert TOKEN_SHAPE.fullmatch(token)
    assert row.token_hash == token_hash(token) == hashlib.sha256(token.encode()).hexdigest()
    assert row.password_fingerprint == hashlib.sha256(employee.password.encode()).hexdigest()
    assert row.created_at == row.last_used_at == NOW
    assert token not in (row.token_hash, row.password_fingerprint, row.name, str(row), repr(row))


def test_the_fingerprint_does_not_depend_on_the_secret_key(employee):
    device, _ = issue(employee)
    with override_settings(SECRET_KEY="another-secret-key-for-this-test-only-0123456789"):
        assert password_fingerprint(employee.password) == device.password_fingerprint
        assert is_live(DeviceToken.objects.select_related("user").get(pk=device.pk), NOW)


def test_the_fingerprint_is_current_only_for_the_hash_it_was_taken_from(employee):
    fingerprint = password_fingerprint(employee.password)
    assert fingerprint_is_current(fingerprint, employee)
    employee.set_password(PASSWORD)  # the same password, a new salt
    assert not fingerprint_is_current(fingerprint, employee)


# --- is_live, at its four boundaries ----------------------------------------------------------------


def test_a_new_token_is_live(employee):
    device, _ = issue(employee)
    assert is_live(device, NOW)


def test_idle_for_ninety_days_less_a_microsecond_is_live_and_ninety_days_is_not(employee):
    device, _ = issue(employee)
    assert is_live(device, NOW + DEVICE_TOKEN_IDLE_LIFETIME - MICROSECOND)
    assert not is_live(device, NOW + DEVICE_TOKEN_IDLE_LIFETIME)


def test_365_days_old_less_a_microsecond_is_live_and_365_days_is_not_however_recently_used(employee):
    device, _ = issue(employee)
    device.last_used_at = NOW + DEVICE_TOKEN_MAXIMUM_LIFETIME - datetime.timedelta(days=1)
    assert is_live(device, NOW + DEVICE_TOKEN_MAXIMUM_LIFETIME - MICROSECOND)
    assert not is_live(device, NOW + DEVICE_TOKEN_MAXIMUM_LIFETIME)


def test_a_token_issued_under_an_earlier_password_is_dead(employee):
    device, _ = issue(employee)
    employee.set_password("Fresh-Lantern-42-Orbit")
    assert not is_live(device, NOW)


def test_a_token_of_an_account_with_an_unusable_password_is_dead_even_if_its_fingerprint_matches(employee):
    employee.set_unusable_password()
    device, _ = issue(employee)
    assert fingerprint_is_current(device.password_fingerprint, employee)
    assert not is_live(device, NOW)


def test_is_live_writes_nothing(employee, django_assert_num_queries):
    device, _ = issue(employee)
    with django_assert_num_queries(0):
        is_live(device, NOW + DEVICE_TOKEN_IDLE_LIFETIME)


# --- record_use ---------------------------------------------------------------------------------------


def test_a_use_is_recorded_at_most_once_an_interval_and_never_backwards(employee):
    device, _ = issue(employee)
    assert record_use(device, NOW + DEVICE_TOKEN_USE_RECORD_INTERVAL - MICROSECOND) is False
    assert DeviceToken.objects.get(pk=device.pk).last_used_at == NOW

    later = NOW + DEVICE_TOKEN_USE_RECORD_INTERVAL
    assert record_use(device, later) is True
    assert DeviceToken.objects.get(pk=device.pk).last_used_at == later == device.last_used_at

    assert record_use(device, NOW) is False  # earlier than the stored time: never back
    assert DeviceToken.objects.get(pk=device.pk).last_used_at == later


def test_a_use_not_yet_due_as_loaded_sends_no_statement(employee, django_assert_num_queries):
    """The time the token was loaded with is checked first, so a request within the interval sends
    nothing; one that is due sends the one conditional UPDATE."""
    device, _ = issue(employee)
    with django_assert_num_queries(0):
        assert record_use(device, NOW + DEVICE_TOKEN_USE_RECORD_INTERVAL - MICROSECOND) is False
    with django_assert_num_queries(1):
        assert record_use(device, NOW + DEVICE_TOKEN_USE_RECORD_INTERVAL) is True


def test_two_uses_in_one_instant_record_once(employee):
    """The condition is the stored value, so the second of two writes for the same instant finds the
    first's time and writes nothing, as two requests at once do."""
    device, _ = issue(employee)
    stale = DeviceToken.objects.get(pk=device.pk)
    later = NOW + 2 * DEVICE_TOKEN_USE_RECORD_INTERVAL
    assert record_use(device, later) is True
    assert record_use(stale, later) is False


# --- delete_dead_tokens --------------------------------------------------------------------------------


def test_dead_tokens_are_deleted_and_live_ones_kept(employee, administrator):
    live, _ = issue(employee, name="Live test phone")
    idle, _ = issue(employee, at=NOW - DEVICE_TOKEN_IDLE_LIFETIME, name="Idle test phone")
    old, _ = issue(employee, at=NOW - DEVICE_TOKEN_MAXIMUM_LIFETIME, name="Old test phone")
    DeviceToken.objects.filter(pk=old.pk).update(last_used_at=NOW)
    someone_elses, _ = issue(administrator, at=NOW - DEVICE_TOKEN_IDLE_LIFETIME)

    assert delete_dead_tokens(employee, NOW) == 2
    assert set(DeviceToken.objects.values_list("pk", flat=True)) == {live.pk, someone_elses.pk}


def test_dead_tokens_are_judged_against_the_row_given(employee):
    """The sign-in passes the row it read under the lock: a password that row holds, not one read
    again, decides which tokens are dead."""
    device, _ = issue(employee)
    locked_row = User.objects.get(pk=employee.pk)
    locked_row.password = "bcrypt_sha256$not-the-stored-hash"  # as if read after a change
    assert delete_dead_tokens(locked_row, NOW) == 1
    assert not DeviceToken.objects.filter(pk=device.pk).exists()


# --- The table -----------------------------------------------------------------------------------------


def test_a_token_goes_with_its_user(db):
    """CASCADE, unlike D-12's PROTECT for references to Users: a credential dies with its account."""
    user = User.objects.create_user("departing@example.com", PASSWORD, name="Dana Departing")
    device, _ = issue(user)
    user.delete()
    assert not DeviceToken.objects.filter(pk=device.pk).exists()


@pytest.mark.parametrize("missing", ["created_at", "last_used_at"])
def test_both_times_are_required(employee, missing):
    values = {"user": employee, "name": "Test phone", "token_hash": "a" * 64, "password_fingerprint": "b" * 64,
              "created_at": NOW, "last_used_at": NOW}
    values[missing] = None
    with pytest.raises(IntegrityError), transaction.atomic():
        DeviceToken.objects.create(**values)


def test_a_token_hash_is_unique(employee):
    issue_kwargs = {"user": employee, "name": "Test phone", "token_hash": "c" * 64, "password_fingerprint": "d" * 64,
                    "created_at": NOW, "last_used_at": NOW}
    DeviceToken.objects.create(**issue_kwargs)
    with pytest.raises(IntegrityError), transaction.atomic():
        DeviceToken.objects.create(**issue_kwargs)
