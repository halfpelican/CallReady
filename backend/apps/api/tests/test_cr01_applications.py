"""CallReady CR-01 (S2-2; C-13): the applications routes, from both roles and signed out.

``GET`` and ``POST /api/applications``; ``GET``, ``PATCH`` and ``DELETE /api/applications/{id}``;
and the "applications" throttle every write shares. The status route is test_cr01_status.py's,
the contact routes test_cr01_contacts.py's, and the owner rule on every route
test_cr01_owner_isolation.py's. Every test that sends a request runs from an Applicant session and
from an Administrator session (``session_client``), so the dual-role matrix sees each route and
method from both (CLAUDE.md section 8).

Since CR-02 (S2-3) the detail also carries ``documents`` and ``meetings`` (test_cr02_links.py), an
application cannot be created as Applied, and reaching Applied needs a linked job ad with text, so
the tests here that reach Applied link one first (``link_job_ad``), and the create that names a
status names Contacted (test_cr02_applied.py has the refusals).
"""

import datetime
import uuid

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.api.application_serializers import (
    APPLICATION_FIELDS,
    NOT_A_CHOICE_MESSAGE,
    NOTHING_TO_CHANGE_MESSAGE,
    ApplicationEditSerializer,
)
from apps.api.application_views import (
    STATUS_ROUTE_CODE,
    STATUS_ROUTE_MESSAGE,
    TOO_MANY_APPLICATIONS_CODE,
    TOO_MANY_APPLICATIONS_MESSAGE,
)
from apps.api.tests.cr01_routes import (
    LIST_URL,
    ROUTES,
    contact_url,
    contacts_url,
    detail_url,
    send,
    snapshot,
    status_url,
)
from apps.applications.models import Application, Contact, PhoneNumber, StatusEvent
from apps.applications.tests.builders import (
    EMPLOYER,
    ROLE_TITLE,
    link_job_ad,
    make_application,
    make_contact,
    make_phone_number,
)
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_CONTACTED,
    APPLICATION_DRAFT,
    APPLICATION_INTERVIEW,
    APPLICATION_NEXT_STEP_MAX_LENGTH,
    APPLICATION_NOTES_MAX_LENGTH,
    APPLICATION_THROTTLE_RATE,
    MAXIMUM_APPLICATIONS_PER_OWNER,
)

pytestmark = pytest.mark.django_db

DETAIL_FIELDS = set(APPLICATION_FIELDS) | {"contacts", "status_events", "documents", "meetings"}


# --- Signed out ------------------------------------------------------------------------------


@pytest.mark.parametrize("route", list(ROUTES))
def test_every_route_and_method_is_401_signed_out(api_client, employee, route):
    """Invariant 4: no valid session is 401, before anything is looked up or read."""
    application = make_application(employee)
    contact = make_contact(application)
    before = snapshot()
    response = send(api_client, route, application.pk, contact.pk, body={"status": "Offer"})
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Session"
    assert snapshot() == before


# --- GET /api/applications -------------------------------------------------------------------


def test_the_list_is_the_callers_applications_newest_first(session_client):
    user = session_client.user
    oldest = make_application(user, employer="Sample Freight Co")
    newest = make_application(user, employer="Example Analytics")
    middle = make_application(user, employer="Placeholder Bank")
    now = timezone.now()
    for application, minutes_ago in ((oldest, 30), (middle, 20), (newest, 10)):
        Application.objects.filter(pk=application.pk).update(
            created_at=now - datetime.timedelta(minutes=minutes_ago)
        )

    response = session_client.client.get(LIST_URL)

    assert response.status_code == 200
    body = response.json()
    assert [item["application_id"] for item in body] == [str(newest.pk), str(middle.pk), str(oldest.pk)]
    for item in body:
        assert set(item) == set(APPLICATION_FIELDS)  # no owner, no contacts, no history


def test_two_applications_created_in_one_instant_are_ordered_by_id(session_client):
    user = session_client.user
    first, second = make_application(user), make_application(user)
    instant = timezone.now()
    Application.objects.filter(pk__in=[first.pk, second.pk]).update(created_at=instant)
    body = session_client.client.get(LIST_URL).json()
    assert [item["application_id"] for item in body] == sorted([str(first.pk), str(second.pk)])


def test_a_user_with_no_applications_gets_an_empty_list(session_client):
    response = session_client.client.get(LIST_URL)
    assert response.status_code == 200
    assert response.json() == []


# --- POST /api/applications ------------------------------------------------------------------


def test_creating_an_application_makes_the_caller_its_owner_and_writes_its_first_event(session_client):
    response = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER}, format="json"
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == DETAIL_FIELDS
    assert (body["role_title"], body["employer"], body["status"]) == (ROLE_TITLE, EMPLOYER, APPLICATION_DRAFT)
    assert body["contacts"] == []
    assert (body["documents"], body["meetings"]) == ([], [])
    assert [(event["sequence"], event["from_status"], event["to_status"]) for event in body["status_events"]] == [
        (1, "", APPLICATION_DRAFT)
    ]
    application = Application.objects.get(pk=body["application_id"])
    assert application.owner == session_client.user
    assert application.status_events.get().changed_by == session_client.user


def test_an_application_may_be_created_with_a_status_and_every_field(session_client):
    fields = {
        "role_title": "Junior Planner",
        "employer": "Sample Freight Co",
        "role_type": "Graduate",
        "source": "LinkedIn",
        "source_url": "https://jobs.example.com/listing/12345?ref=demo",
        # Not Applied, which a new application cannot be since S2-3 (test_cr02_applied.py).
        "status": APPLICATION_CONTACTED,
        "applied_on": "2026-11-20",
        "closes_on": "2026-12-15",
        "next_step": "Wait for the phone screen.",
        "next_step_due": "2026-12-05",
        "resume_version_label": "Graduate v3",
        "notes": "Referred by a careers fair stand.",
    }
    response = session_client.client.post(LIST_URL, fields, format="json")
    assert response.status_code == 201
    body = response.json()
    for name, value in fields.items():
        assert body[name] == value, name
    assert body["status_events"][0]["to_status"] == APPLICATION_CONTACTED


def test_an_owner_in_the_body_is_never_read(session_client, employee, administrator):
    someone_else = administrator if session_client.user == employee else employee
    response = session_client.client.post(
        LIST_URL,
        {"role_title": ROLE_TITLE, "employer": EMPLOYER, "owner": str(someone_else.pk),
         "owner_id": str(someone_else.pk)},
        format="json",
    )
    assert response.status_code == 201
    assert Application.objects.get(pk=response.json()["application_id"]).owner == session_client.user
    assert not Application.objects.filter(owner=someone_else).exists()


@pytest.mark.parametrize(
    "body, field",
    [
        ({"employer": EMPLOYER}, "role_title"),
        ({"role_title": ROLE_TITLE}, "employer"),
        ({"role_title": "   ", "employer": EMPLOYER}, "role_title"),
        ({"role_title": "x" * 256, "employer": EMPLOYER}, "role_title"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "status": "Hired"}, "status"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "status": "applied"}, "status"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "source": "seek"}, "source"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "source_url": "not an address"}, "source_url"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "source_url": "javascript:alert(1)"}, "source_url"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "applied_on": "2026-13-01"}, "applied_on"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "next_step_due": "soon"}, "next_step_due"),
        ({"role_title": ROLE_TITLE, "employer": EMPLOYER, "notes": "a\x00b"}, "notes"),
    ],
    ids=[
        "no role title", "no employer", "blank role title", "role title too long", "unknown status",
        "status in the wrong case", "source in the wrong case", "malformed URL", "script URL",
        "impossible date", "unparseable date", "NUL in notes",
    ],
)
def test_an_invalid_application_is_refused_and_nothing_is_written(session_client, body, field):
    response = session_client.client.post(LIST_URL, body, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert not Application.objects.exists()
    assert not StatusEvent.objects.exists()


def test_a_lone_surrogate_is_refused_not_a_500(session_client):
    """``json.loads`` turns a ``\\ud800`` escape into a lone surrogate, which the database cannot
    store; DRF's CharField refuses it first (D-65). Sent as raw JSON, because the test client's
    renderer cannot encode one."""
    response = session_client.client.post(
        LIST_URL, data='{"role_title": "Analyst", "employer": "Example\\ud800"}',
        content_type="application/json",
    )
    assert response.status_code == 400
    assert "employer" in response.json()
    assert not Application.objects.exists()


@pytest.mark.parametrize("field", ["status", "source"])
def test_a_lone_surrogate_in_a_choice_is_refused_without_repeating_it(session_client, field):
    """DRF's own refusal of a choice repeats the value sent, which the reply then cannot encode:
    a 500 until the requirements audit of S2-2. The message here repeats nothing."""
    response = session_client.client.post(
        LIST_URL, data='{"role_title": "Analyst", "employer": "Sample Freight Co", "%s": "Applied\\ud800"}' % field,
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.json() == {field: [NOT_A_CHOICE_MESSAGE]}
    assert not Application.objects.exists()


def test_a_lone_surrogate_in_the_source_of_an_edit_is_refused(session_client):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.patch(
        detail_url(application.pk), data='{"source": "Seek\\ud800"}', content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json() == {"source": [NOT_A_CHOICE_MESSAGE]}
    assert snapshot() == before


@pytest.mark.parametrize("field", ["role_type", "notes", "next_step", "resume_version_label", "source_url"])
def test_null_is_refused_for_a_text_field(session_client, field):
    """``""`` clears an optional text field; ``null`` is a 400 (the contract)."""
    response = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, field: None}, format="json"
    )
    assert response.status_code == 400
    assert set(response.json()) == {field}
    application = make_application(session_client.user, notes="Kept.")
    before = snapshot()
    response = session_client.client.patch(detail_url(application.pk), {field: None}, format="json")
    assert response.status_code == 400
    assert set(response.json()) == {field}
    assert snapshot() == before


@pytest.mark.parametrize("written", ["20261120", "2026-W47-5", "2026-1-5", "2026-11-20T10:00:00", "20/11/2026"])
def test_a_date_must_be_written_year_month_day(session_client, written):
    """``YYYY-MM-DD`` and nothing else, though Python 3.12 would read the first three."""
    response = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, "applied_on": written}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"applied_on": ["Date has wrong format. Use one of these formats instead: YYYY-MM-DD."]}
    assert not Application.objects.exists()


def test_a_date_written_year_month_day_is_accepted(session_client):
    response = session_client.client.post(
        LIST_URL,
        {"role_title": ROLE_TITLE, "employer": EMPLOYER, "applied_on": "2026-11-20", "closes_on": "2026-12-01",
         "next_step_due": "2026-12-05"},
        format="json",
    )
    assert response.status_code == 201
    stored = Application.objects.get(pk=response.json()["application_id"])
    assert (stored.applied_on, stored.closes_on, stored.next_step_due) == (
        datetime.date(2026, 11, 20), datetime.date(2026, 12, 1), datetime.date(2026, 12, 5)
    )


# --- The limits (Benjamin's ruling on the security review of S2-2) -----------------------------


@pytest.mark.parametrize(
    "field, limit", [("notes", APPLICATION_NOTES_MAX_LENGTH), ("next_step", APPLICATION_NEXT_STEP_MAX_LENGTH)]
)
def test_notes_and_next_step_are_held_to_their_lengths_on_create_and_edit(session_client, field, limit):
    accepted = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, field: "x" * limit}, format="json"
    )
    assert accepted.status_code == 201
    assert len(accepted.json()[field]) == limit
    refused = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, field: "x" * (limit + 1)}, format="json"
    )
    assert refused.status_code == 400
    assert set(refused.json()) == {field}
    assert Application.objects.count() == 1

    application_id = accepted.json()["application_id"]
    assert session_client.client.patch(detail_url(application_id), {field: "y" * limit},
                                       format="json").status_code == 200
    before = snapshot()
    refused = session_client.client.patch(detail_url(application_id), {field: "z" * (limit + 1)}, format="json")
    assert refused.status_code == 400
    assert set(refused.json()) == {field}
    assert snapshot() == before


def test_an_owner_holds_at_most_the_maximum_number_of_applications(session_client, employee, administrator):
    """Accepted while the owner holds one fewer, refused at the cap, nothing written; another
    owner is not counted against them."""
    user = session_client.user
    Application.objects.bulk_create(
        [Application(owner=user, role_title=ROLE_TITLE, employer=EMPLOYER)
         for _ in range(MAXIMUM_APPLICATIONS_PER_OWNER - 1)]
    )
    someone_else = administrator if user == employee else employee
    make_application(someone_else)

    accepted = session_client.client.post(LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER},
                                          format="json")
    assert accepted.status_code == 201
    assert Application.objects.filter(owner=user).count() == MAXIMUM_APPLICATIONS_PER_OWNER

    before = snapshot()
    refused = session_client.client.post(LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER},
                                         format="json")
    assert refused.status_code == 409
    assert refused.json() == {"detail": TOO_MANY_APPLICATIONS_MESSAGE, "code": TOO_MANY_APPLICATIONS_CODE}
    # The 409 comes before the body is read: an invalid body at the cap is the 409, not a 400.
    for invalid in ({}, {"role_title": "", "status": "Hired"}, [ROLE_TITLE]):
        response = session_client.client.post(LIST_URL, invalid, format="json")
        assert response.status_code == 409, invalid
        assert response.json()["code"] == TOO_MANY_APPLICATIONS_CODE
    assert snapshot() == before


def test_a_body_that_is_not_an_object_is_refused(session_client):
    response = session_client.client.post(LIST_URL, [ROLE_TITLE, EMPLOYER], format="json")
    assert response.status_code == 400
    assert response.json() == {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}
    assert not Application.objects.exists()


def test_an_edit_whose_body_is_not_an_object_is_refused_not_a_500(session_client):
    """``"status" in`` a number would raise; the view checks the body is an object first."""
    application = make_application(session_client.user)
    response = session_client.client.patch(detail_url(application.pk), data="5", content_type="application/json")
    assert response.status_code == 400
    assert response.json() == {"non_field_errors": ["Invalid data. Expected a dictionary, but got int."]}


# --- GET /api/applications/{id} --------------------------------------------------------------


def test_the_detail_carries_contacts_numbers_and_the_history_by_sequence(session_client):
    user = session_client.user
    application = make_application(user)
    desk = make_contact(application, name="Talent team")
    make_phone_number(desk, "(03) 7010 2481", label="desk")
    recruiter = make_contact(application, name="Pat Placeholder")
    make_phone_number(recruiter, "0491 570 156", label="mobile")
    make_phone_number(recruiter, "(02) 5550 3170", label="switchboard")
    link_job_ad(application)
    application.change_status(APPLICATION_APPLIED, changed_by=user)
    application.change_status(APPLICATION_INTERVIEW, changed_by=user)
    # One instant for every event: the history must still read in the order it was made.
    StatusEvent.objects.filter(application=application).update(changed_at=application.created_at)

    response = session_client.client.get(detail_url(application.pk))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == DETAIL_FIELDS
    assert [contact["name"] for contact in body["contacts"]] == ["Pat Placeholder", "Talent team"]
    assert set(body["contacts"][0]) == {"contact_id", "name", "organisation", "role", "email", "phone_numbers"}
    assert [(number["e164"], number["label"], number["valid"]) for number in body["contacts"][0]["phone_numbers"]] == [
        ("+61255503170", "switchboard", True),
        ("+61491570156", "mobile", True),
    ]
    assert set(body["contacts"][0]["phone_numbers"][0]) == {"phone_number_id", "e164", "label", "valid"}
    assert [(event["sequence"], event["from_status"], event["to_status"]) for event in body["status_events"]] == [
        (1, "", APPLICATION_DRAFT),
        (2, APPLICATION_DRAFT, APPLICATION_APPLIED),
        (3, APPLICATION_APPLIED, APPLICATION_INTERVIEW),
    ]
    assert set(body["status_events"][0]) == {
        "status_event_id", "sequence", "from_status", "to_status", "changed_at"
    }


def test_an_unknown_id_is_404(session_client):
    response = session_client.client.get(detail_url(uuid.uuid4()))
    assert response.status_code == 404
    assert response.json() == {"detail": "No Application matches the given query."}


# --- PATCH /api/applications/{id} ------------------------------------------------------------


def test_an_edit_changes_the_fields_sent_and_writes_no_event(session_client):
    user = session_client.user
    application = make_application(user, notes="First note.", role_type="Internship")
    link_job_ad(application)
    application.change_status(APPLICATION_APPLIED, changed_by=user)

    response = session_client.client.patch(
        detail_url(application.pk),
        {"notes": "Called back on Monday.", "next_step_due": "2026-12-09", "source": "Seek"},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == DETAIL_FIELDS
    assert (body["notes"], body["next_step_due"], body["source"]) == ("Called back on Monday.", "2026-12-09", "Seek")
    stored = Application.objects.get(pk=application.pk)
    assert (stored.notes, stored.role_type, stored.status) == ("Called back on Monday.", "Internship", APPLICATION_APPLIED)
    assert stored.updated_at >= application.updated_at
    assert StatusEvent.objects.filter(application=application).count() == 2


def test_an_edit_may_clear_an_optional_field(session_client):
    application = make_application(session_client.user, source="uni", applied_on=datetime.date(2026, 11, 2))
    response = session_client.client.patch(
        detail_url(application.pk), {"source": "", "applied_on": None}, format="json"
    )
    assert response.status_code == 200
    stored = Application.objects.get(pk=application.pk)
    assert (stored.source, stored.applied_on) == ("", None)


@pytest.mark.parametrize("value", [APPLICATION_INTERVIEW, APPLICATION_DRAFT, "Hired", None])
def test_a_status_in_an_edit_is_refused_with_a_code_and_nothing_is_saved(session_client, value):
    """C-13: refused, not ignored, whatever the value, the status already stored included."""
    application = make_application(session_client.user, notes="Unchanged.")
    before = snapshot()

    response = session_client.client.patch(
        detail_url(application.pk), {"status": value, "notes": "Not saved."}, format="json"
    )

    assert response.status_code == 400
    assert response.json() == {"detail": STATUS_ROUTE_MESSAGE, "code": STATUS_ROUTE_CODE}
    assert snapshot() == before


@pytest.mark.parametrize("body", [{}, {"owner": "someone"}, {"application_id": str(uuid.uuid4())}],
                         ids=["empty", "only an unknown field", "only a read-only field"])
def test_an_edit_that_changes_nothing_is_refused(session_client, body):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.patch(detail_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert response.json() == {"non_field_errors": [NOTHING_TO_CHANGE_MESSAGE]}
    assert snapshot() == before


@pytest.mark.parametrize(
    "body, field",
    [
        ({"role_title": ""}, "role_title"),
        ({"employer": "x" * 256}, "employer"),
        ({"source": "Indeed"}, "source"),
        ({"source_url": "ftp:/broken"}, "source_url"),
        ({"closes_on": "31/12/2026"}, "closes_on"),
    ],
)
def test_an_invalid_edit_is_refused_and_nothing_is_saved(session_client, body, field):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.patch(detail_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert field in response.json()
    assert snapshot() == before


def test_an_edit_saved_from_a_stale_copy_does_not_write_its_old_status_back(session_client):
    """The mechanism, not only the outcome: the edit serializer saves with ``update_fields``
    naming the fields sent, so a copy loaded before a status change, edited and saved, leaves the
    newer status alone. A full ``save()`` of the same stale copy would write Draft back over
    Applied (the models module docstring's first bypass), and the test shows that too."""
    user = session_client.user
    application = make_application(user)
    link_job_ad(application)
    stale = Application.objects.get(pk=application.pk)
    application.change_status(APPLICATION_APPLIED, changed_by=user)
    assert stale.status == APPLICATION_DRAFT

    serializer = ApplicationEditSerializer(stale, data={"notes": "Edited from the stale copy."}, partial=True)
    assert serializer.is_valid(), serializer.errors
    serializer.save()

    stored = Application.objects.get(pk=application.pk)
    assert (stored.status, stored.notes) == (APPLICATION_APPLIED, "Edited from the stale copy.")
    stale.save()  # what update_fields protects against
    assert Application.objects.get(pk=application.pk).status == APPLICATION_DRAFT


def test_an_edit_through_the_route_leaves_a_changed_status_alone(session_client):
    user = session_client.user
    application = make_application(user)
    link_job_ad(application)
    assert session_client.client.post(status_url(application.pk), {"status": APPLICATION_APPLIED},
                                      format="json").status_code == 200
    response = session_client.client.patch(detail_url(application.pk), {"notes": "Edited."}, format="json")
    assert response.status_code == 200
    assert Application.objects.get(pk=application.pk).status == APPLICATION_APPLIED


# --- DELETE /api/applications/{id} -----------------------------------------------------------


def test_deleting_an_application_removes_its_contacts_numbers_and_events(session_client):
    user = session_client.user
    application = make_application(user)
    contact = make_contact(application)
    make_phone_number(contact)
    link_job_ad(application)
    application.change_status(APPLICATION_APPLIED, changed_by=user)
    kept = make_application(user, employer="Sample Freight Co")

    response = session_client.client.delete(detail_url(application.pk))

    assert response.status_code == 204
    assert response.content == b""
    assert not Application.objects.filter(pk=application.pk).exists()
    assert not Contact.objects.filter(application_id=application.pk).exists()
    assert not PhoneNumber.objects.filter(contact_id=contact.pk).exists()
    assert not StatusEvent.objects.filter(application_id=application.pk).exists()
    assert Application.objects.filter(pk=kept.pk).exists()
    assert session_client.client.get(detail_url(application.pk)).status_code == 404


# --- The "applications" throttle ----------------------------------------------------------------

APPLICATION_LIMIT = ScopedRateThrottle().parse_rate(APPLICATION_THROTTLE_RATE)[0]


def refused_writes(client, application):
    """One refused request on each of the seven write pairs: each spends from the budget, since
    the throttle is checked before the body is read or the id looked up."""
    nobody = uuid.uuid4
    return [
        lambda: client.post(LIST_URL, {}, format="json"),  # 400
        lambda: client.patch(detail_url(nobody()), {"notes": "x"}, format="json"),  # 404
        lambda: client.delete(detail_url(nobody())),  # 404
        lambda: client.post(status_url(application.pk), {"status": "Nope"}, format="json"),  # 400
        lambda: client.post(contacts_url(nobody()), {}, format="json"),  # 404
        lambda: client.patch(contact_url(application.pk, nobody()), {"name": "x"}, format="json"),  # 404
        lambda: client.delete(contact_url(application.pk, nobody())),  # 404
    ]


def spend_the_budget(client, application):
    writes = refused_writes(client, application)
    for number in range(APPLICATION_LIMIT):
        assert writes[number % len(writes)]().status_code in (400, 404), number
    return writes


def test_every_write_shares_one_budget_and_reading_is_not_throttled(session_client):
    """All seven write pairs spend from the one "applications" budget, refused requests included;
    past it each of the seven is 429, and the two reads still answer."""
    client = session_client.client
    application = make_application(session_client.user)
    writes = spend_the_budget(client, application)

    assert len(writes) == 7
    for write in writes:
        response = write()
        assert response.status_code == 429, response.content
        assert int(response["Retry-After"]) > 0
    assert client.get(LIST_URL).status_code == 200
    assert client.get(detail_url(application.pk)).status_code == 200
    assert application.status_events.count() == 1


def test_a_valid_write_past_the_limit_writes_nothing(session_client):
    client = session_client.client
    application = make_application(session_client.user)
    contact = make_contact(application)
    link_job_ad(application)  # so that the status change below is a valid write (S2-3)
    spend_the_budget(client, application)
    before = snapshot()

    for response in (
        client.post(LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER}, format="json"),
        client.patch(detail_url(application.pk), {"notes": "Past the limit."}, format="json"),
        client.post(status_url(application.pk), {"status": APPLICATION_APPLIED}, format="json"),
        client.post(contacts_url(application.pk), {"name": "Casey Example"}, format="json"),
        client.patch(contact_url(application.pk, contact.pk), {"name": "Renamed"}, format="json"),
        client.delete(contact_url(application.pk, contact.pk)),
        client.delete(detail_url(application.pk)),
    ):
        assert response.status_code == 429
    assert snapshot() == before


def test_one_users_budget_is_not_anothers(session_client, employee, administrator):
    """Counted per user: once one user's budget is spent, another, of the other role, still
    writes."""
    spend_the_budget(session_client.client, make_application(session_client.user))
    assert session_client.client.post(LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER},
                                      format="json").status_code == 429

    someone_else = administrator if session_client.user == employee else employee
    other_client = APIClient()
    other_client.force_login(someone_else)
    response = other_client.post(LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER}, format="json")
    assert response.status_code == 201
    assert Application.objects.filter(owner=someone_else).count() == 1


# --- CSRF, which a session's writes need (D-21), pinned before S2-4 adds token sign-in ---------


def test_a_session_write_needs_the_csrf_token(session_client):
    """From a client that enforces CSRF, as a browser does: without ``X-CSRFToken`` the write is
    refused and nothing is written; with the token ``GET /api/auth/me`` set, it is accepted."""
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(session_client.user)
    assert client.get("/api/auth/me").status_code == 200
    token = client.cookies[settings.CSRF_COOKIE_NAME].value
    body = {"role_title": ROLE_TITLE, "employer": EMPLOYER}

    refused = client.post(LIST_URL, body, format="json")
    assert refused.status_code == 403
    assert "CSRF" in refused.json()["detail"]
    assert not Application.objects.exists()

    accepted = client.post(LIST_URL, body, format="json", HTTP_X_CSRFTOKEN=token)
    assert accepted.status_code == 201
    assert Application.objects.filter(owner=session_client.user).count() == 1
