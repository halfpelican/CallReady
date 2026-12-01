"""Two status changes on one application at the same time (Benjamin's ruling during S2-1).

``Application.change_status()`` locks the application's row before it reads the stored status and
the last sequence number. A second change therefore waits for the first to commit, then reads the
status and the number the first wrote: its event is numbered after the first's, and its
``from_status`` is the status the first set.

**Deterministic, not timed**, as ``apps/api/tests/test_fr03_unlock_concurrency.py`` is. The first
change runs in a thread and is held just before it writes its event, by replacing
``StatusEvent.objects.create``: by then it holds the row lock and has read the last number. The
second change starts in another thread, and the test waits until Postgres reports a connection
waiting on a lock (``pg_stat_activity``), or until the second change has finished, before letting
the first go on. Every wait has a timeout, so a regression fails rather than hangs.

**What it catches, measured on 1 December 2026 by removing ``select_for_update()``.** The second
change still waits then, but later: at its UPDATE of the row, which the first change's UPDATE
holds. By then it has read the old status and the old last number, so once the first commits it
writes a second event 2, and ``status_events_unique_sequence_per_application`` refuses it. The
test fails with that IntegrityError. The lock has to come before the reads, not merely before the
write.

**``transaction=True``**: each thread has its own connection, which cannot see a test
transaction's uncommitted rows, so this test commits for real. ``serialized_rollback`` restores the
rows the migrations seeded before the next test.
"""

from __future__ import annotations

import threading
import time

import pytest
from django.db import connection, connections

from apps.applications.models import Application, StatusEvent
from apps.applications.tests.builders import link_job_ad, make_application
from apps.core.constants import APPLICATION_APPLIED, APPLICATION_DRAFT, APPLICATION_INTERVIEW

pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)

# The longest any wait here lasts before the test fails instead. Only a regression reaches it.
PATIENCE = 30


class ChangeThread(threading.Thread):
    """One change_status() call, in a thread of its own and so on its own database connection,
    closed when it ends. What it returned or raised is kept for the test."""

    def __init__(self, name, application_id, status, user):
        super().__init__(name=name, daemon=True)
        self.application_id = application_id
        self.status = status
        self.user = user
        self.event = None
        self.error: BaseException | None = None

    def run(self):
        try:
            application = Application.objects.get(pk=self.application_id)
            self.event = application.change_status(self.status, changed_by=self.user)
        except BaseException as error:  # re-raised in the test's own thread
            self.error = error
        finally:
            connections.close_all()


def another_connection_is_waiting_on_a_lock() -> bool:
    """Whether a connection to this test database, other than this one, is waiting on a lock.
    The test's own connection is in autocommit, so each read is a fresh snapshot."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
            "AND pid <> pg_backend_pid() AND wait_event_type = 'Lock'"
        )
        return cursor.fetchone()[0] > 0


def waited_on_a_lock(thread: ChangeThread) -> bool:
    """True once another connection waits on a lock; False if ``thread`` finished first."""
    deadline = time.monotonic() + PATIENCE
    while time.monotonic() < deadline:
        if another_connection_is_waiting_on_a_lock():
            return True
        thread.join(0.01)  # paces the poll, and notices the thread finishing
        if not thread.is_alive():
            return another_connection_is_waiting_on_a_lock()
    raise AssertionError(f"{thread.name} neither waited on a lock nor finished within {PATIENCE}s")


def test_two_changes_at_once_take_consecutive_numbers(monkeypatch, employee):
    application = make_application(employee)  # committed, with its first event, number 1
    link_job_ad(application)  # CR-02 (S2-3): the first change is to Applied, which needs one

    real_create = StatusEvent.objects.create
    first_holds_the_lock = threading.Event()
    second_has_waited = threading.Event()

    def create_holding_the_first_change(**fields):
        if threading.current_thread().name == "first change":
            first_holds_the_lock.set()
            if not second_has_waited.wait(PATIENCE):
                raise AssertionError(f"the second change was not started within {PATIENCE}s")
        return real_create(**fields)

    monkeypatch.setattr(StatusEvent.objects, "create", create_holding_the_first_change)

    first = ChangeThread("first change", application.pk, APPLICATION_APPLIED, employee)
    first.start()
    assert first_holds_the_lock.wait(PATIENCE), "the first change never reached its event"
    second = ChangeThread("second change", application.pk, APPLICATION_INTERVIEW, employee)
    second.start()
    waited = waited_on_a_lock(second)
    second_has_waited.set()
    for thread in (first, second):
        thread.join(PATIENCE)
    assert not [thread.name for thread in (first, second) if thread.is_alive()]

    assert waited, "the second change did not wait for the first change's row lock"
    for thread in (first, second):
        if thread.error is not None:
            raise thread.error
    assert (first.event.sequence, second.event.sequence) == (2, 3)
    assert list(application.status_events.values_list("sequence", "from_status", "to_status")) == [
        (1, "", APPLICATION_DRAFT),
        (2, APPLICATION_DRAFT, APPLICATION_APPLIED),
        (3, APPLICATION_APPLIED, APPLICATION_INTERVIEW),
    ]
    assert Application.objects.get(pk=application.pk).status == APPLICATION_INTERVIEW
