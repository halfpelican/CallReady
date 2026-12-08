"""CR-01's vocabularies, and the model fields built from them (S2-1).

The values are pinned exactly, in order, so that a change is a decision rather than an edit: the
phone reads the status and source strings back by exact match (C-12), and
test_phone_agreement.py holds them to the phone's own enums.
"""

import pytest
from django.core.exceptions import ValidationError

from apps.applications.models import Application, StatusEvent
from apps.applications.tests.builders import make_application
from apps.core import constants
from apps.core.models import VOCABULARY_MAX_LENGTH


def test_the_eight_statuses_are_cr01s_spelled_as_the_phone_stores_them():
    assert constants.APPLICATION_STATUS_VALUES == (
        "Draft", "Applied", "Contacted", "Interview", "Offer", "Rejected", "Withdrawn", "Closed",
    )
    assert (
        constants.APPLICATION_DRAFT, constants.APPLICATION_APPLIED,
        constants.APPLICATION_CONTACTED, constants.APPLICATION_INTERVIEW,
        constants.APPLICATION_OFFER, constants.APPLICATION_REJECTED,
        constants.APPLICATION_WITHDRAWN, constants.APPLICATION_CLOSED,
    ) == constants.APPLICATION_STATUS_VALUES


def test_live_means_applied_contacted_or_interview():
    assert constants.LIVE_APPLICATION_STATUSES == ("Applied", "Contacted", "Interview")
    assert set(constants.LIVE_APPLICATION_STATUSES) < set(constants.APPLICATION_STATUS_VALUES)


def test_a_new_application_is_a_draft_by_default():
    assert constants.DEFAULT_APPLICATION_STATUS == "Draft"
    assert constants.DEFAULT_APPLICATION_STATUS not in constants.LIVE_APPLICATION_STATUSES


def test_the_five_sources_are_spelled_as_the_phone_stores_them():
    assert constants.APPLICATION_SOURCE_VALUES == ("Seek", "LinkedIn", "direct", "uni", "other")
    assert (
        constants.APPLICATION_SOURCE_SEEK, constants.APPLICATION_SOURCE_LINKEDIN,
        constants.APPLICATION_SOURCE_DIRECT, constants.APPLICATION_SOURCE_UNI,
        constants.APPLICATION_SOURCE_OTHER,
    ) == constants.APPLICATION_SOURCE_VALUES


def test_numbers_are_read_as_australian_by_default():
    assert constants.PHONE_NUMBER_DEFAULT_REGION == "AU"


def test_the_routes_constants_are_s2_2s():
    """Benjamin's rulings for S2-2 name the contact default, the contact and application caps and
    the two text lengths; the number cap and the write rate were set by the build. All are pinned,
    so that changing any is a decision."""
    assert constants.DEFAULT_CONTACT_NAME == "Hiring Panel"
    assert constants.MAXIMUM_PHONE_NUMBERS_PER_CONTACT == 10
    assert constants.APPLICATION_THROTTLE_RATE == "30/min"
    assert constants.MAXIMUM_CONTACTS_PER_APPLICATION == 50
    assert constants.MAXIMUM_APPLICATIONS_PER_OWNER == 2000
    assert constants.MAXIMUM_STATUS_EVENTS_PER_APPLICATION == 200
    assert constants.APPLICATION_NOTES_MAX_LENGTH == 10_000
    assert constants.APPLICATION_NEXT_STEP_MAX_LENGTH == 1_000


@pytest.mark.parametrize("name", ["APPLICATION_STATUS_VALUES", "APPLICATION_SOURCE_VALUES"])
def test_vocabulary_values_are_distinct_strings_that_fit_the_column(name):
    values = getattr(constants, name)
    assert isinstance(values, tuple)
    assert len(set(values)) == len(values)
    for value in values:
        assert isinstance(value, str) and value == value.strip() and value
        assert len(value) <= VOCABULARY_MAX_LENGTH


def choices_of(model, field_name):
    return [value for value, _ in model._meta.get_field(field_name).choices]


def test_every_vocabulary_column_takes_its_choices_from_the_constants():
    assert choices_of(Application, "status") == list(constants.APPLICATION_STATUS_VALUES)
    assert choices_of(Application, "source") == list(constants.APPLICATION_SOURCE_VALUES)
    assert choices_of(StatusEvent, "from_status") == list(constants.APPLICATION_STATUS_VALUES)
    assert choices_of(StatusEvent, "to_status") == list(constants.APPLICATION_STATUS_VALUES)
    assert Application._meta.get_field("status").default == constants.DEFAULT_APPLICATION_STATUS


@pytest.mark.django_db
def test_full_clean_refuses_a_status_outside_the_vocabulary(employee):
    application = make_application(employee)
    application.status = "Hired"
    with pytest.raises(ValidationError) as caught:
        application.full_clean()
    assert set(caught.value.error_dict) == {"status"}


@pytest.mark.django_db
@pytest.mark.parametrize("source", ["seek", "Linkedin", "Direct", "referral"])
def test_full_clean_refuses_a_source_outside_the_vocabulary(employee, source):
    # Exact spelling: the phone matches a source by its exact text, and since S4-1 it reads any
    # other non-empty text as "other", so a source spelled "Linkedin" would reach it as "other".
    application = make_application(employee, source=source)
    with pytest.raises(ValidationError) as caught:
        application.full_clean()
    assert set(caught.value.error_dict) == {"source"}


@pytest.mark.django_db
@pytest.mark.parametrize("source", ["", *constants.APPLICATION_SOURCE_VALUES])
def test_full_clean_accepts_each_source_and_none(employee, source):
    make_application(employee, source=source).full_clean()
