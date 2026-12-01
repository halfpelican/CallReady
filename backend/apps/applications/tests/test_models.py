"""Application, Contact and PhoneNumber's shape (CR-01, S2-1): the defaults, the owner, the
cascades and one number per contact. Status events are test_status_events.py's, and number
normalisation test_phone_numbers.py's."""

import uuid

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.applications.models import Application, Contact, PhoneNumber, StatusEvent
from apps.applications.tests.builders import (
    EMPLOYER,
    MOBILE_E164,
    MOBILE_TYPED,
    ROLE_TITLE,
    make_application,
    make_contact,
    make_phone_number,
)
from apps.core.constants import DEFAULT_APPLICATION_STATUS, DEFAULT_CONTACT_NAME
from conftest import PASSWORD

pytestmark = pytest.mark.django_db


def test_a_new_application_holds_the_defaults(employee):
    application = make_application(employee)
    application.refresh_from_db()
    assert isinstance(application.pk, uuid.UUID)
    assert application.owner == employee
    assert (application.role_title, application.employer) == (ROLE_TITLE, EMPLOYER)
    assert application.status == DEFAULT_APPLICATION_STATUS == "Draft"
    # Text not recorded is blank; a date not recorded is null.
    for name in ("role_type", "source", "source_url", "next_step", "resume_version_label", "notes"):
        assert getattr(application, name) == "", name
    for name in ("applied_on", "closes_on", "next_step_due"):
        assert getattr(application, name) is None, name
    assert application.created_at is not None
    assert application.updated_at >= application.created_at
    application.full_clean()


def test_each_table_is_keyed_by_a_uuid_in_its_own_column():
    assert {
        model: model._meta.pk.column for model in (Application, Contact, PhoneNumber, StatusEvent)
    } == {
        Application: "application_id",
        Contact: "contact_id",
        PhoneNumber: "phone_number_id",
        StatusEvent: "status_event_id",
    }


def test_full_clean_requires_an_owner_a_role_title_and_an_employer():
    with pytest.raises(ValidationError) as caught:
        Application().full_clean()
    assert set(caught.value.error_dict) == {"owner", "role_title", "employer"}


def test_an_application_without_an_owner_is_refused_and_nothing_is_written():
    with pytest.raises(IntegrityError), transaction.atomic():
        Application.objects.create(role_title=ROLE_TITLE, employer=EMPLOYER)
    assert not Application.objects.exists()
    assert not StatusEvent.objects.exists()


def test_an_owner_who_has_applications_cannot_be_deleted(employee):
    """PROTECT, as Document.uploaded_by is: a user's deletion never removes their applications
    silently, and never leaves one without an owner."""
    application = make_application(employee)
    with pytest.raises(ProtectedError), transaction.atomic():
        employee.delete()
    assert Application.objects.get(pk=application.pk).owner_id == employee.pk


def test_an_owner_whose_applications_are_gone_can_be_deleted():
    owner = get_user_model().objects.create_user(
        "sam.sample@example.com", PASSWORD, name="Sam Sample"
    )
    make_application(owner).delete()
    owner.delete()
    assert not get_user_model().objects.filter(pk=owner.pk).exists()


def test_deleting_an_application_deletes_its_contacts_numbers_and_events(employee):
    application = make_application(employee)
    contact = make_contact(application)
    make_phone_number(contact)
    other = make_application(employee, employer="Sample Freight Co")
    other_number = make_phone_number(make_contact(other))

    application.delete()

    assert not Contact.objects.filter(application_id=application.pk).exists()
    assert not PhoneNumber.objects.filter(contact_id=contact.pk).exists()
    assert not StatusEvent.objects.filter(application_id=application.pk).exists()
    # Another application's rows are untouched.
    assert PhoneNumber.objects.filter(pk=other_number.pk).exists()
    assert StatusEvent.objects.filter(application=other).count() == 1


def test_deleting_a_contact_deletes_its_numbers_and_keeps_the_application(employee):
    application = make_application(employee)
    contact = make_contact(application)
    make_phone_number(contact)
    kept = make_phone_number(make_contact(application, name="Talent team"))

    contact.delete()

    assert Application.objects.filter(pk=application.pk).exists()
    assert not PhoneNumber.objects.filter(contact_id=contact.pk).exists()
    assert PhoneNumber.objects.filter(pk=kept.pk).exists()


def test_a_contact_needs_a_name_and_nothing_else(employee):
    application = make_application(employee)
    with pytest.raises(ValidationError) as caught:
        Contact(application=application).full_clean()
    assert set(caught.value.error_dict) == {"name"}
    contact = Contact.objects.create(application=application, name="Talent team")
    contact.refresh_from_db()
    assert (contact.organisation, contact.role, contact.email) == ("", "", "")
    contact.full_clean()


@pytest.mark.parametrize("name", ["", "   ", None], ids=["empty", "whitespace", "None"])
def test_a_contact_saved_without_a_name_is_named_hiring_panel(employee, name):
    """Benjamin's ruling for S2-2, applied in Contact.save() so every path that saves a contact
    gets it, and a contact can be renamed afterwards."""
    contact = Contact(application=make_application(employee), name=name)
    contact.save()
    assert Contact.objects.get(pk=contact.pk).name == DEFAULT_CONTACT_NAME == "Hiring Panel"
    contact.name = "Pat Placeholder"
    contact.save()
    assert Contact.objects.get(pk=contact.pk).name == "Pat Placeholder"


def test_full_clean_refuses_a_malformed_email(employee):
    contact = make_contact(make_application(employee), email="not an address")
    with pytest.raises(ValidationError) as caught:
        contact.full_clean()
    assert set(caught.value.error_dict) == {"email"}


def test_a_number_may_appear_only_once_on_one_contact(employee):
    """The database constraint, compared after normalisation: the second form is the same
    number, so the insert is refused."""
    contact = make_contact(make_application(employee))
    make_phone_number(contact, MOBILE_TYPED)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_phone_number(contact, "+61 491 570 156")
    assert list(PhoneNumber.objects.filter(contact=contact).values_list("e164", flat=True)) == [
        MOBILE_E164
    ]


def test_the_same_number_may_belong_to_several_contacts_and_applications(employee):
    first = make_application(employee)
    second = make_application(employee, employer="Sample Freight Co")
    contacts = [
        make_contact(first),
        make_contact(first, name="Talent team"),
        make_contact(second),
    ]
    for contact in contacts:
        make_phone_number(contact, MOBILE_TYPED)
    assert PhoneNumber.objects.filter(e164=MOBILE_E164).count() == 3


def test_a_contact_may_have_several_numbers(employee):
    contact = make_contact(make_application(employee))
    make_phone_number(contact, MOBILE_TYPED, label="mobile")
    make_phone_number(contact, "(02) 5550 3170", label="switchboard")
    assert set(contact.phone_numbers.values_list("e164", "label")) == {
        (MOBILE_E164, "mobile"),
        ("+61255503170", "switchboard"),
    }
