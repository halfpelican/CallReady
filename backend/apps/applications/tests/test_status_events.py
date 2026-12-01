"""An application's status history (CR-01, S2-1): the first event on creation, one event per
change through Application.change_status(), none for an unchanged status, the sequence number
that orders them, and two of the write paths the models module docstring names as going around
it, pinned so that the docstring's claim is checked rather than trusted. Two changes at once are
test_status_event_concurrency.py's.

Since CR-02 (S2-3) an application reaches Applied only while it links a job ad with text, so every
test here that changes to Applied links one first (``link_job_ad``), the way a user would. The rule
itself is test_snapshot.py's."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.applications.models import Application, StatusEvent
from apps.applications.tests.builders import link_job_ad, make_application
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_CLOSED,
    APPLICATION_CONTACTED,
    APPLICATION_DRAFT,
    APPLICATION_INTERVIEW,
    APPLICATION_OFFER,
    APPLICATION_REJECTED,
    APPLICATION_WITHDRAWN,
)
from conftest import PASSWORD

pytestmark = pytest.mark.django_db


def stored_status(application):
    return Application.objects.values_list("status", flat=True).get(pk=application.pk)


@pytest.mark.parametrize("owner_fixture", ["employee", "administrator"])
def test_creating_an_application_writes_its_first_event(request, owner_fixture):
    """Owner only, not role-scoped: either role may own an application, and its first event is
    by its owner, at the moment it was created, from blank to the status it was created with."""
    owner = request.getfixturevalue(owner_fixture)
    application = make_application(owner)

    (event,) = StatusEvent.objects.filter(application=application)
    assert event.sequence == 1
    assert event.from_status == ""
    assert event.to_status == APPLICATION_DRAFT == application.status
    assert event.changed_by == owner
    assert event.changed_at == application.created_at


def test_an_application_created_with_another_status_records_that_status(employee):
    """Interview, not Applied: since S2-3 an insert as Applied is refused, having no job ad yet
    (test_snapshot.py)."""
    application = make_application(employee, status=APPLICATION_INTERVIEW)
    (event,) = application.status_events.all()
    assert (event.from_status, event.to_status) == ("", APPLICATION_INTERVIEW)


def test_the_application_and_its_first_event_are_written_together(employee, monkeypatch):
    """One transaction: if the event cannot be written, neither is the application."""

    def refuse(**kwargs):
        raise RuntimeError("the event could not be written")

    monkeypatch.setattr(StatusEvent.objects, "create", refuse)
    with pytest.raises(RuntimeError):
        make_application(employee)
    assert not Application.objects.exists()


def test_a_change_writes_the_status_and_exactly_one_event(employee):
    application = make_application(employee)
    link_job_ad(application)

    event = application.change_status(APPLICATION_APPLIED, changed_by=employee)

    assert stored_status(application) == APPLICATION_APPLIED == application.status
    assert StatusEvent.objects.filter(application=application).count() == 2
    assert StatusEvent.objects.get(pk=event.pk) == event
    assert event.sequence == 2
    assert (event.from_status, event.to_status) == (APPLICATION_DRAFT, APPLICATION_APPLIED)
    assert event.changed_by == employee
    application.refresh_from_db()
    assert event.changed_at == application.updated_at
    # Not strictly later: the clock moves in steps of about 15 ms here, so the change can carry
    # the creation's own instant (the reason StatusEvent.sequence exists).
    assert application.updated_at >= application.created_at


def test_a_change_to_the_status_already_stored_writes_nothing(employee):
    application = make_application(employee, status=APPLICATION_INTERVIEW)
    updated_at = Application.objects.get(pk=application.pk).updated_at

    assert application.change_status(APPLICATION_INTERVIEW, changed_by=employee) is None

    assert StatusEvent.objects.filter(application=application).count() == 1
    assert Application.objects.get(pk=application.pk).updated_at == updated_at
    # And it took no number: the next real change is 2.
    assert application.change_status(APPLICATION_OFFER, changed_by=employee).sequence == 2


def test_any_status_may_follow_any_other(employee):
    """CR-01 sets no transition rules: back to Draft from Closed, or Applied again after Rejected,
    are changes like any other."""
    application = make_application(employee)
    link_job_ad(application)
    path = [
        APPLICATION_APPLIED, APPLICATION_REJECTED, APPLICATION_APPLIED, APPLICATION_CONTACTED,
        APPLICATION_INTERVIEW, APPLICATION_OFFER, APPLICATION_WITHDRAWN, APPLICATION_CLOSED,
        APPLICATION_DRAFT,
    ]
    previous = APPLICATION_DRAFT
    for status in path:
        event = application.change_status(status, changed_by=employee)
        assert (event.from_status, event.to_status) == (previous, status)
        previous = status
    assert StatusEvent.objects.filter(application=application).count() == 1 + len(path)
    assert stored_status(application) == APPLICATION_DRAFT
    # Each change took the next number: no gaps, no repeats, in the order the changes were made.
    assert list(application.status_events.values_list("sequence", "to_status")) == list(
        enumerate([APPLICATION_DRAFT, *path], start=1)
    )


def test_a_change_compares_with_the_stored_status_not_the_instances(employee):
    """A stale instance still records what its change replaced: the status in the row, which
    change_status() reads under a lock, not the one the instance was loaded with."""
    application = make_application(employee)
    link_job_ad(application)
    stale = Application.objects.get(pk=application.pk)
    application.change_status(APPLICATION_APPLIED, changed_by=employee)

    assert stale.status == APPLICATION_DRAFT
    assert stale.change_status(APPLICATION_APPLIED, changed_by=employee) is None
    assert stale.status == APPLICATION_APPLIED

    stale.status = APPLICATION_DRAFT  # stale again, in memory only
    event = stale.change_status(APPLICATION_INTERVIEW, changed_by=employee)
    assert (event.from_status, event.to_status) == (APPLICATION_APPLIED, APPLICATION_INTERVIEW)


def test_a_status_outside_the_vocabulary_is_refused_and_nothing_is_written(employee):
    application = make_application(employee)
    with pytest.raises(ValidationError) as caught:
        application.change_status("Hired", changed_by=employee)
    assert set(caught.value.error_dict) == {"status"}
    assert stored_status(application) == APPLICATION_DRAFT
    assert StatusEvent.objects.filter(application=application).count() == 1


def test_the_status_and_its_event_are_written_together(employee, monkeypatch):
    """One transaction: if the event cannot be written, the status is not changed either."""
    application = make_application(employee)
    link_job_ad(application)

    def refuse(**kwargs):
        raise RuntimeError("the event could not be written")

    monkeypatch.setattr(StatusEvent.objects, "create", refuse)
    with pytest.raises(RuntimeError):
        application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert stored_status(application) == APPLICATION_DRAFT


def test_an_event_outlives_the_user_who_made_it(employee):
    """changed_by is set NULL when that user is deleted, and the event stays."""
    application = make_application(employee)
    link_job_ad(application)
    helper = get_user_model().objects.create_user(
        "casey.example@example.com", PASSWORD, name="Casey Example"
    )
    event = application.change_status(APPLICATION_APPLIED, changed_by=helper)

    helper.delete()

    event.refresh_from_db()
    assert event.changed_by is None
    assert (event.from_status, event.to_status) == (APPLICATION_DRAFT, APPLICATION_APPLIED)


# --- The sequence number: the order the events were made in (Benjamin's ruling during S2-1) ----


def test_events_with_the_same_changed_at_come_back_in_the_order_they_were_made(employee):
    """Two changes inside one clock tick share a changed_at; the history must still read in the
    order they were made. Forced here by giving every event one timestamp."""
    application = make_application(employee)
    link_job_ad(application)
    path = [APPLICATION_APPLIED, APPLICATION_CONTACTED, APPLICATION_INTERVIEW, APPLICATION_OFFER]
    for status in path:
        application.change_status(status, changed_by=employee)
    StatusEvent.objects.filter(application=application).update(changed_at=application.created_at)

    assert list(application.status_events.values_list("sequence", "from_status", "to_status")) == [
        (1, "", APPLICATION_DRAFT),
        (2, APPLICATION_DRAFT, APPLICATION_APPLIED),
        (3, APPLICATION_APPLIED, APPLICATION_CONTACTED),
        (4, APPLICATION_CONTACTED, APPLICATION_INTERVIEW),
        (5, APPLICATION_INTERVIEW, APPLICATION_OFFER),
    ]
    assert StatusEvent._meta.ordering == ["application_id", "sequence"]


def test_each_application_numbers_its_own_events(employee):
    first = make_application(employee)
    second = make_application(employee, employer="Sample Freight Co")
    link_job_ad(first)
    link_job_ad(second)
    first.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert second.change_status(APPLICATION_APPLIED, changed_by=employee).sequence == 2
    assert list(first.status_events.values_list("sequence", flat=True)) == [1, 2]
    assert list(second.status_events.values_list("sequence", flat=True)) == [1, 2]


def test_the_database_refuses_a_number_the_application_already_has(employee):
    application = make_application(employee)
    with pytest.raises(IntegrityError), transaction.atomic():
        StatusEvent.objects.create(
            application=application, sequence=1, from_status=APPLICATION_DRAFT,
            to_status=APPLICATION_APPLIED, changed_by=employee,
        )
    assert list(application.status_events.values_list("sequence", flat=True)) == [1]


def test_an_event_created_directly_without_a_number_is_refused(employee):
    """The model numbers only the events its two writers make (StatusEvent's docstring)."""
    application = make_application(employee)
    with pytest.raises(IntegrityError), transaction.atomic():
        StatusEvent.objects.create(
            application=application, from_status=APPLICATION_DRAFT,
            to_status=APPLICATION_APPLIED, changed_by=employee,
        )
    assert application.status_events.count() == 1


def test_a_change_continues_after_a_number_written_directly(employee):
    """A number written directly past the last leaves a gap, and the next change follows it
    rather than reusing a number in the gap (StatusEvent's docstring)."""
    application = make_application(employee)
    link_job_ad(application)
    StatusEvent.objects.create(
        application=application, sequence=5, from_status=APPLICATION_DRAFT,
        to_status=APPLICATION_DRAFT, changed_by=employee,
    )
    assert application.change_status(APPLICATION_APPLIED, changed_by=employee).sequence == 6


def test_an_application_with_no_events_numbers_its_first_change_1(employee):
    """bulk_create() goes around save() and writes no first event (the models module
    docstring); the first change then takes number 1."""
    (application,) = Application.objects.bulk_create(
        [Application(owner=employee, role_title="Junior Planner", employer="Sample Freight Co")]
    )
    assert not application.status_events.exists()
    link_job_ad(application)
    event = application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert (event.sequence, event.from_status) == (1, APPLICATION_DRAFT)


# --- Write paths that go around change_status(), named in the models module docstring ----------


def test_queryset_update_of_status_writes_no_event(employee):
    application = make_application(employee)
    Application.objects.filter(pk=application.pk).update(status=APPLICATION_OFFER)
    assert stored_status(application) == APPLICATION_OFFER
    assert StatusEvent.objects.filter(application=application).count() == 1


def test_save_with_an_edited_status_writes_it_with_no_event(employee):
    """The bypass S2-2's routes must avoid: an ordinary save() of an existing row writes the
    status the instance holds, and records nothing."""
    application = make_application(employee)
    application.status = APPLICATION_INTERVIEW
    application.save()
    assert stored_status(application) == APPLICATION_INTERVIEW
    assert StatusEvent.objects.filter(application=application).count() == 1


def test_save_with_update_fields_naming_no_status_leaves_the_status_alone(employee):
    """What the docstring tells a route to do instead: a stale instance's save of its other
    fields does not write its old status back over a change made since."""
    application = make_application(employee)
    link_job_ad(application)
    stale = Application.objects.get(pk=application.pk)
    application.change_status(APPLICATION_APPLIED, changed_by=employee)

    stale.notes = "Sent the portfolio link."
    with transaction.atomic():
        stale.save(update_fields=["notes", "updated_at"])

    assert stored_status(application) == APPLICATION_APPLIED
    assert Application.objects.get(pk=application.pk).notes == "Sent the portfolio link."
