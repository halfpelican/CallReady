"""CallReady CR-01 (S2-2; C-13): the contact routes, from both roles.

``POST /api/applications/{id}/contacts``, and ``PATCH`` and ``DELETE
/api/applications/{id}/contacts/{contact_id}``. Numbers travel inside the contact. Covered here:
normalisation and its refusals, the server-only refusal of letters read as digits beside the
extension markers that still pass, duplicates compared after normalisation, the validity flag,
the "Hiring Panel" default, and a ``phone_numbers`` list replacing a contact's numbers in one
transaction. Signed out these routes are 401 (test_cr01_applications.py), and on someone else's
application 404 (test_cr01_owner_isolation.py).

Every number is an ACMA fiction number from the phone's allow-list, or a visibly broken form of
one.
"""

import re

import pytest

from apps.api.application_serializers import DUPLICATE_NUMBER_MESSAGE, NOTHING_TO_CHANGE_MESSAGE
from apps.api.application_views import TOO_MANY_CONTACTS_CODE, TOO_MANY_CONTACTS_MESSAGE
from apps.api.tests.cr01_routes import contact_url, contacts_url, snapshot
from apps.applications.models import Application, Contact, PhoneNumber
from apps.applications.phone_numbers import LETTERS_MESSAGE, NOT_NORMALISABLE_MESSAGE
from apps.applications.tests.builders import make_application, make_contact, make_phone_number
from apps.core.constants import (
    DEFAULT_CONTACT_NAME,
    MAXIMUM_CONTACTS_PER_APPLICATION,
    MAXIMUM_PHONE_NUMBERS_PER_CONTACT,
)

pytestmark = pytest.mark.django_db

CONTACT_FIELDS = {"contact_id", "name", "organisation", "role", "email", "phone_numbers"}
FICTION_MOBILES = ["0491 570 006", "0491 570 110", "0491 570 156", "0491 570 157", "0491 570 158",
                   "0491 570 159", "0491 570 313", "0491 570 737", "0491 571 266", "0491 579 212",
                   "0491 579 455"]


def numbers_of(contact_id):
    return sorted(PhoneNumber.objects.filter(contact_id=contact_id).values_list("e164", "label"))


# --- POST .../contacts --------------------------------------------------------------------------


def test_a_contact_is_added_with_its_numbers_normalised(session_client):
    application = make_application(session_client.user)

    response = session_client.client.post(
        contacts_url(application.pk),
        {"name": "Pat Placeholder", "organisation": "Example Talent Partners", "role": "Recruiter",
         "email": "pat.placeholder@example.com",
         "phone_numbers": [{"number": "0491 570 156", "label": "mobile"},
                           {"number": "(03) 7010 2481", "label": "desk"}]},
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == CONTACT_FIELDS
    assert (body["name"], body["organisation"], body["role"], body["email"]) == (
        "Pat Placeholder", "Example Talent Partners", "Recruiter", "pat.placeholder@example.com"
    )
    assert [(number["e164"], number["label"], number["valid"]) for number in body["phone_numbers"]] == [
        ("+61370102481", "desk", True),
        ("+61491570156", "mobile", True),
    ]
    contact = Contact.objects.get(pk=body["contact_id"])
    assert contact.application_id == application.pk
    assert numbers_of(contact.pk) == [("+61370102481", "desk"), ("+61491570156", "mobile")]


def test_a_contact_may_be_added_without_numbers(session_client):
    application = make_application(session_client.user)
    response = session_client.client.post(contacts_url(application.pk), {"name": "Talent team"}, format="json")
    assert response.status_code == 201
    assert response.json()["phone_numbers"] == []
    assert response.json()["organisation"] == ""


@pytest.mark.parametrize("body", [{}, {"name": ""}, {"name": "   "}, {"name": None}, {"phone_numbers": []}],
                         ids=["no name", "blank name", "whitespace name", "null name", "numbers but no name"])
def test_a_contact_saved_without_a_name_is_named_hiring_panel(session_client, body):
    application = make_application(session_client.user)
    response = session_client.client.post(contacts_url(application.pk), body, format="json")
    assert response.status_code == 201
    assert response.json()["name"] == DEFAULT_CONTACT_NAME == "Hiring Panel"
    assert Contact.objects.get(pk=response.json()["contact_id"]).name == DEFAULT_CONTACT_NAME


@pytest.mark.parametrize(
    "typed, message",
    [
        ("5550 0000", NOT_NORMALISABLE_MESSAGE),
        ("0061 491 570 156", NOT_NORMALISABLE_MESSAGE),
        ("1800 160 4011", NOT_NORMALISABLE_MESSAGE),
        ("", NOT_NORMALISABLE_MESSAGE),
        ("Private", NOT_NORMALISABLE_MESSAGE),
        ("0491 570 156 mob", LETTERS_MESSAGE),
        ("0491 570 156 (mobile)", LETTERS_MESSAGE),
        ("+61 491 570 156 ext", LETTERS_MESSAGE),
    ],
    ids=["local only", "starts with 0", "not possible", "blank", "a word", "letters after",
         "a word in brackets", "an extension marker with no extension"],
)
def test_a_number_that_cannot_be_stored_is_refused_and_nothing_is_written(session_client, typed, message):
    application = make_application(session_client.user)
    before = snapshot()

    response = session_client.client.post(
        contacts_url(application.pk),
        {"name": "Pat Placeholder", "phone_numbers": [{"number": "0491 570 006"}, {"number": typed}]},
        format="json",
    )

    assert response.status_code == 400
    # Keyed on the refused entry's place in the list, as DRF 3.18 keys a list's item errors.
    assert response.json() == {"phone_numbers": {"1": {"number": [message]}}}
    # The message never repeats the number: no run of three digits from anything typed.
    assert not re.search(r"\d{3}", message)
    assert snapshot() == before


@pytest.mark.parametrize(
    "typed, expected",
    [("(02) 5550 3170 ext. 23", "+61255503170"), ("03 7010 2481 x23", "+61370102481"),
     ("03 7010 2481 extension 23", "+61370102481"), ("Mob: 0491 570 156", "+61491570156")],
    ids=["ext.", "x", "extension", "a label before the number"],
)
def test_extension_markers_and_a_label_before_the_number_are_accepted(session_client, typed, expected):
    """An extension is dropped, as the shared cases require, and letters the library does not read
    as digits are no reason to refuse."""
    application = make_application(session_client.user)
    response = session_client.client.post(
        contacts_url(application.pk), {"phone_numbers": [{"number": typed}]}, format="json"
    )
    assert response.status_code == 201
    assert [number["e164"] for number in response.json()["phone_numbers"]] == [expected]


def test_the_same_number_twice_in_one_contact_is_refused_after_normalisation(session_client):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(
        contacts_url(application.pk),
        {"phone_numbers": [{"number": "0491 570 156"}, {"number": "(03) 7010 2481"},
                           {"number": "+61 491 570 156"}]},
        format="json",
    )
    assert response.status_code == 400
    assert response.json() == {"phone_numbers": {"2": {"number": [DUPLICATE_NUMBER_MESSAGE]}}}
    assert snapshot() == before


def test_a_contact_holds_at_most_the_maximum_number_of_numbers(session_client):
    application = make_application(session_client.user)
    numbers = [{"number": number} for number in FICTION_MOBILES]
    assert len(numbers) == MAXIMUM_PHONE_NUMBERS_PER_CONTACT + 1

    refused = session_client.client.post(contacts_url(application.pk), {"phone_numbers": numbers},
                                         format="json")
    assert refused.status_code == 400
    assert "phone_numbers" in refused.json()
    assert not Contact.objects.exists()

    accepted = session_client.client.post(
        contacts_url(application.pk), {"phone_numbers": numbers[:MAXIMUM_PHONE_NUMBERS_PER_CONTACT]},
        format="json",
    )
    assert accepted.status_code == 201
    assert len(accepted.json()["phone_numbers"]) == MAXIMUM_PHONE_NUMBERS_PER_CONTACT


def test_a_possible_number_that_is_not_valid_is_stored_and_flagged(session_client):
    """Rule 4: possible is enough to store (C-13), and ``valid`` says the rest (Benjamin's ruling)."""
    application = make_application(session_client.user)
    response = session_client.client.post(
        contacts_url(application.pk),
        {"phone_numbers": [{"number": "0491 570"}, {"number": "0491 570 157"}]},
        format="json",
    )
    assert response.status_code == 201
    assert [(number["e164"], number["valid"]) for number in response.json()["phone_numbers"]] == [
        ("+61491570", False),
        ("+61491570157", True),
    ]


@pytest.mark.parametrize(
    "body, field",
    [({"email": "not an address"}, "email"), ({"name": "x" * 256}, "name"),
     ({"organisation": "x" * 256}, "organisation"), ({"role": "a\x00b"}, "role"),
     ({"phone_numbers": [{"number": "0491 570 156", "label": "x" * 256}]}, "phone_numbers"),
     ({"phone_numbers": [{"label": "mobile"}]}, "phone_numbers"),
     ({"phone_numbers": "0491 570 156"}, "phone_numbers"),
     ({"phone_numbers": [{"number": None}]}, "phone_numbers")],
    ids=["email", "long name", "long organisation", "NUL in role", "long label", "no number",
         "not a list", "null number"],
)
def test_an_invalid_contact_is_refused_and_nothing_is_written(session_client, body, field):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(contacts_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert snapshot() == before


def test_an_application_holds_at_most_the_maximum_number_of_contacts(session_client):
    """Accepted while the application holds one fewer, refused at the cap with a 409 and its code,
    nothing written. Counted under the application's row lock."""
    application = make_application(session_client.user)
    Contact.objects.bulk_create(
        [Contact(application=application, name=f"Desk {index}") for index in range(MAXIMUM_CONTACTS_PER_APPLICATION - 1)]
    )
    accepted = session_client.client.post(contacts_url(application.pk), {"name": "Pat Placeholder"}, format="json")
    assert accepted.status_code == 201
    assert application.contacts.count() == MAXIMUM_CONTACTS_PER_APPLICATION

    before = snapshot()
    refused = session_client.client.post(
        contacts_url(application.pk), {"name": "Casey Example", "phone_numbers": [{"number": "0491 570 006"}]},
        format="json",
    )
    assert refused.status_code == 409
    assert refused.json() == {"detail": TOO_MANY_CONTACTS_MESSAGE, "code": TOO_MANY_CONTACTS_CODE}
    # The 409 comes before the body is read: an invalid body at the cap is the 409, not a 400.
    for invalid in ({"email": "not an address"}, {"phone_numbers": [{"number": "5550 0000"}]}, ["Pat"]):
        response = session_client.client.post(contacts_url(application.pk), invalid, format="json")
        assert response.status_code == 409, invalid
        assert response.json()["code"] == TOO_MANY_CONTACTS_CODE
    assert snapshot() == before
    # Another application of the same owner is not counted against it.
    other = make_application(session_client.user, employer="Sample Freight Co")
    assert session_client.client.post(contacts_url(other.pk), {}, format="json").status_code == 201


def test_someone_elses_application_at_its_contact_cap_is_404_not_409(session_client, employee, administrator):
    """The owner rule comes first: the cap says nothing about an application the caller cannot
    reach."""
    someone_else = administrator if session_client.user == employee else employee
    theirs = make_application(someone_else)
    Contact.objects.bulk_create(
        [Contact(application=theirs, name=f"Desk {index}") for index in range(MAXIMUM_CONTACTS_PER_APPLICATION)]
    )
    before = snapshot()
    response = session_client.client.post(contacts_url(theirs.pk), {"name": "Pat Placeholder"}, format="json")
    assert response.status_code == 404
    assert response.json() == {"detail": "No Application matches the given query."}
    assert snapshot() == before


def test_an_application_named_in_the_body_is_never_read(session_client, employee, administrator):
    """Mass assignment: the contact goes on the application in the path, whatever the body says,
    and nothing is attached to another user's application."""
    application = make_application(session_client.user)
    someone_else = administrator if session_client.user == employee else employee
    theirs = make_application(someone_else)
    response = session_client.client.post(
        contacts_url(application.pk),
        {"name": "Pat Placeholder", "application": str(theirs.pk), "application_id": str(theirs.pk)},
        format="json",
    )
    assert response.status_code == 201
    assert Contact.objects.get(pk=response.json()["contact_id"]).application_id == application.pk
    assert not theirs.contacts.exists()


def test_a_number_entry_cannot_name_a_stored_value_or_another_contact(session_client, employee, administrator):
    """Mass assignment: ``e164`` and ``contact`` inside an entry are not fields. The number stored is
    the one typed, normalised, on the contact being written; another user's contact is untouched."""
    application = make_application(session_client.user)
    someone_else = administrator if session_client.user == employee else employee
    their_contact = make_contact(make_application(someone_else))
    make_phone_number(their_contact, "(02) 5550 3170")
    before_theirs = numbers_of(their_contact.pk)

    response = session_client.client.post(
        contacts_url(application.pk),
        {"name": "Pat Placeholder",
         "phone_numbers": [{"number": "0491 570 156", "e164": "+61491570110", "contact": str(their_contact.pk),
                            "contact_id": str(their_contact.pk)}]},
        format="json",
    )

    assert response.status_code == 201
    contact_id = response.json()["contact_id"]
    assert numbers_of(contact_id) == [("+61491570156", "")]
    assert numbers_of(their_contact.pk) == before_theirs


# --- PATCH .../contacts/{contact_id} ------------------------------------------------------------


def contact_with_numbers(user):
    application = make_application(user)
    contact = make_contact(application, name="Pat Placeholder")
    make_phone_number(contact, "0491 570 156", label="mobile")
    make_phone_number(contact, "(03) 7010 2481", label="desk")
    return application, contact


def test_an_edit_without_phone_numbers_leaves_them_alone(session_client):
    application, contact = contact_with_numbers(session_client.user)
    response = session_client.client.patch(contact_url(application.pk, contact.pk),
                                           {"role": "Talent Partner"}, format="json")
    assert response.status_code == 200
    assert response.json()["role"] == "Talent Partner"
    assert response.json()["name"] == "Pat Placeholder"
    assert numbers_of(contact.pk) == [("+61370102481", "desk"), ("+61491570156", "mobile")]


def test_a_phone_numbers_list_replaces_the_contacts_numbers(session_client):
    application, contact = contact_with_numbers(session_client.user)
    response = session_client.client.patch(
        contact_url(application.pk, contact.pk),
        {"phone_numbers": [{"number": "+61 491 570 156", "label": "work mobile"},
                           {"number": "(02) 5550 3170", "label": "switchboard"}]},
        format="json",
    )
    assert response.status_code == 200
    assert numbers_of(contact.pk) == [("+61255503170", "switchboard"), ("+61491570156", "work mobile")]
    assert [number["e164"] for number in response.json()["phone_numbers"]] == ["+61255503170", "+61491570156"]


def test_an_empty_phone_numbers_list_removes_every_number(session_client):
    application, contact = contact_with_numbers(session_client.user)
    response = session_client.client.patch(contact_url(application.pk, contact.pk),
                                           {"phone_numbers": []}, format="json")
    assert response.status_code == 200
    assert response.json()["phone_numbers"] == []
    assert numbers_of(contact.pk) == []


def test_a_refused_edit_changes_neither_the_contact_nor_its_numbers(session_client):
    """The whole body is validated before anything is written, so a bad number in the new list
    leaves the old numbers and the other fields as they were."""
    application, contact = contact_with_numbers(session_client.user)
    before = snapshot()
    response = session_client.client.patch(
        contact_url(application.pk, contact.pk),
        {"name": "Renamed", "phone_numbers": [{"number": "0491 570 110"}, {"number": "0491 570 156 mob"}]},
        format="json",
    )
    assert response.status_code == 400
    assert snapshot() == before


@pytest.mark.parametrize("body", [[{"label": "mobile"}], [{}], [{"number": "0491 570 110"}, {"label": "desk"}]],
                         ids=["a label and no number", "an empty entry", "the second entry has no number"])
def test_a_number_entry_without_a_number_is_a_400_in_an_edit_not_a_500(session_client, body):
    """The security review of S2-2: DRF treats a nested field under a partial serializer as
    optional, so an entry with no ``number`` reached validation without one and raised a KeyError.
    Now it is DRF's own "required" refusal, keyed on the entry, and nothing changes."""
    application, contact = contact_with_numbers(session_client.user)
    before = snapshot()
    response = session_client.client.patch(contact_url(application.pk, contact.pk),
                                           {"phone_numbers": body}, format="json")
    assert response.status_code == 400
    index = str(len(body) - 1)
    assert response.json() == {"phone_numbers": {index: {"number": ["This field is required."]}}}
    assert snapshot() == before


@pytest.mark.parametrize("name", ["", "   ", None], ids=["blank", "whitespace", "null"])
def test_an_edit_to_a_blank_name_stores_hiring_panel_and_it_can_be_renamed(session_client, name):
    application, contact = contact_with_numbers(session_client.user)
    url = contact_url(application.pk, contact.pk)
    assert session_client.client.patch(url, {"name": name}, format="json").json()["name"] == DEFAULT_CONTACT_NAME
    assert session_client.client.patch(url, {"name": "Sam Sample"}, format="json").json()["name"] == "Sam Sample"
    assert Contact.objects.get(pk=contact.pk).name == "Sam Sample"


def test_an_edit_that_changes_nothing_is_refused(session_client):
    application, contact = contact_with_numbers(session_client.user)
    before = snapshot()
    response = session_client.client.patch(contact_url(application.pk, contact.pk), {}, format="json")
    assert response.status_code == 400
    assert response.json() == {"non_field_errors": [NOTHING_TO_CHANGE_MESSAGE]}
    assert snapshot() == before


def test_a_contact_on_another_of_the_callers_applications_is_404(session_client):
    """The contact id must be on the application in the path, even when the caller owns both."""
    first = make_application(session_client.user)
    second, contact = contact_with_numbers(session_client.user)
    before = snapshot()
    for response in (
        session_client.client.patch(contact_url(first.pk, contact.pk), {"name": "Moved"}, format="json"),
        session_client.client.delete(contact_url(first.pk, contact.pk)),
    ):
        assert response.status_code == 404
        assert response.json() == {"detail": "No Application matches the given query."}
    assert snapshot() == before


# --- DELETE .../contacts/{contact_id} -----------------------------------------------------------


def test_deleting_a_contact_removes_its_numbers_and_nothing_else(session_client):
    application, contact = contact_with_numbers(session_client.user)
    kept = make_contact(application, name="Talent team")
    make_phone_number(kept, "0491 570 158")

    response = session_client.client.delete(contact_url(application.pk, contact.pk))

    assert response.status_code == 204
    assert not Contact.objects.filter(pk=contact.pk).exists()
    assert numbers_of(contact.pk) == []
    assert numbers_of(kept.pk) == [("+61491570158", "")]
    assert Application.objects.filter(pk=application.pk).exists()
    assert session_client.client.delete(contact_url(application.pk, contact.pk)).status_code == 404
