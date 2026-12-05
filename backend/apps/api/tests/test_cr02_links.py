"""CallReady CR-02 (S2-3): "Documents and Meetings can be linked to an Application", from both roles
and signed out.

``POST /api/applications/{id}/documents`` and ``/meetings``, ``DELETE .../documents/{document_id}``
and ``.../meetings/{meeting_id}``, and the detail's two new lists, including, since S2-5's fix
round, a link whose kind is blank or not one of the four. The owner rule against the role rule is
test_cr02_scope.py's, the Applied rule test_cr02_applied.py's, and a link racing a delete
test_cr02_link_concurrency.py's.

Which sessions the tests use:

- **The link-route tests run from both roles** (``session_client``), so the dual-role matrix sees
  each route and method from an Applicant session and from an Administrator session (CLAUDE.md
  section 8).
- **The ruling-3 tests run as the Administrator**, who holds ``manage_documents`` and
  ``manage_meetings``, the permissions the platform's deletes need; in one of them an Applicant owner
  makes the link and reads the detail, and the Administrator deletes.
- **The locked job ad an owner can no longer read** is tested from an Applicant owner, with its
  mirror from an Administrator owner, since which one reads the narrowed ad is the point.
- **The signed-out test has no session.**
"""

import datetime
import uuid

import pytest
from django.conf import settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.api.application_serializers import APPLICATION_FIELDS, NOT_A_CHOICE_MESSAGE, NOT_AN_ID_MESSAGE
from apps.api.application_views import (
    COVER_LETTER_ALREADY_LINKED_CODE,
    DOCUMENT_ALREADY_LINKED_CODE,
    DOCUMENT_ALREADY_LINKED_MESSAGE,
    JOB_AD_ALREADY_LINKED_CODE,
    KIND_ALREADY_LINKED_CODES,
    KIND_ALREADY_LINKED_MESSAGE,
    MEETING_ALREADY_LINKED_CODE,
    MEETING_ALREADY_LINKED_MESSAGE,
    RESUME_ALREADY_LINKED_CODE,
    SNAPSHOT_LOCKED_CODE,
    SNAPSHOT_LOCKED_MESSAGE,
    TOO_MANY_DOCUMENTS_CODE,
    TOO_MANY_DOCUMENTS_MESSAGE,
    TOO_MANY_MEETINGS_CODE,
    TOO_MANY_MEETINGS_MESSAGE,
)
from apps.api.tests.cr01_routes import LIST_URL, detail_url, snapshot, status_url
from apps.api.tests.cr02_routes import (
    LINK_ROUTES,
    NOT_FOUND,
    TARGET_OF,
    body_for,
    document_url,
    documents_url,
    meeting_url,
    meetings_url,
    send_link,
)
from apps.applications.models import Application, ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import (
    link_document_without_narrowing,
    link_documents_of_known_and_strange_kinds,
    link_job_ad,
    link_meeting_without_narrowing,
    make_application,
    make_document,
    make_meeting,
)
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_COVER_LETTER,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_KINDS,
    APPLICATION_DOCUMENT_OTHER,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_DRAFT,
    APPLICATION_INTERVIEW,
    APPLICATION_STATUS_VALUES,
    APPLICATION_THROTTLE_RATE,
    DOCUMENT_INDEXED,
    MAXIMUM_DOCUMENTS_PER_APPLICATION,
    MAXIMUM_MEETINGS_PER_APPLICATION,
    SNAPSHOT_DOCUMENT_KINDS,
)
from apps.documents.models import Document
from apps.meetings.models import Meeting

pytestmark = pytest.mark.django_db

LINKED_DOCUMENT_FIELDS = {"document_id", "title", "file_type", "status", "kind", "linked_at"}
LINKED_MEETING_FIELDS = {"meeting_id", "title", "meeting_date", "linked_at"}
APPLICATION_LIMIT = ScopedRateThrottle().parse_rate(APPLICATION_THROTTLE_RATE)[0]


def link(client, application, document, kind=APPLICATION_DOCUMENT_OTHER):
    return client.post(documents_url(application.pk), {"document": str(document.pk), "kind": kind}, format="json")


def link_by_route(client, application, meeting):
    return client.post(meetings_url(application.pk), {"meeting": str(meeting.pk)}, format="json")


def applied(user):
    """An application at Applied, reached the legitimate way, with its job ad."""
    application = make_application(user)
    ad = link_job_ad(application)
    application.change_status(APPLICATION_APPLIED, changed_by=user)
    return application, ad


# --- Signed out --------------------------------------------------------------------------------------


@pytest.mark.parametrize("route", list(LINK_ROUTES))
def test_every_link_route_is_401_signed_out(api_client, employee, route):
    application = make_application(employee)
    target = make_document(employee) if TARGET_OF[route] == "document" else make_meeting()
    if route.startswith("DELETE /api/applications/{id}/documents"):
        link_document_without_narrowing(application, target, APPLICATION_DOCUMENT_OTHER)
    elif route.startswith("DELETE /api/applications/{id}/meetings"):
        link_meeting_without_narrowing(application, target)
    before = snapshot()
    response = send_link(api_client, route, application.pk, target.pk, body=body_for(route, target.pk))
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Session"
    assert snapshot() == before


# --- POST /api/applications/{id}/documents -----------------------------------------------------------


def test_a_document_is_linked_and_the_reply_is_the_link_as_the_detail_lists_it(session_client):
    user = session_client.user
    application = make_application(user)
    document = make_document(user)

    response = link(session_client.client, application, document, APPLICATION_DOCUMENT_JOB_AD)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == LINKED_DOCUMENT_FIELDS
    assert (body["document_id"], body["title"], body["file_type"], body["status"], body["kind"]) == (
        str(document.pk), document.title, "txt", DOCUMENT_INDEXED, APPLICATION_DOCUMENT_JOB_AD
    )
    assert ApplicationDocument.objects.get(application=application).document_id == document.pk
    assert session_client.client.get(detail_url(application.pk)).json()["documents"] == [body]


def test_the_detail_lists_documents_by_kind_then_time_and_meetings_oldest_first(session_client):
    user = session_client.user
    application = make_application(user)
    other_first = make_document(user, title="Synthetic portfolio")
    resume = make_document(user, title="Synthetic resume")
    other_second = make_document(user, title="Synthetic transcript of results")
    ad = make_document(user, title="Synthetic ad")
    letter = make_document(user, title="Synthetic letter")
    client = session_client.client
    for document, kind in ((other_first, APPLICATION_DOCUMENT_OTHER), (resume, APPLICATION_DOCUMENT_RESUME),
                           (other_second, APPLICATION_DOCUMENT_OTHER), (ad, APPLICATION_DOCUMENT_JOB_AD),
                           (letter, APPLICATION_DOCUMENT_COVER_LETTER)):
        assert link(client, application, document, kind).status_code == 201
    later = make_meeting(title="Synthetic interview", meeting_date=datetime.date(2026, 11, 28))
    earlier = make_meeting(title="Synthetic phone screen", meeting_date=datetime.date(2026, 11, 21))
    for meeting in (later, earlier):
        assert link_by_route(client, application, meeting).status_code == 201

    body = client.get(detail_url(application.pk)).json()

    assert [(item["title"], item["kind"]) for item in body["documents"]] == [
        ("Synthetic ad", "job_ad"), ("Synthetic resume", "resume"), ("Synthetic letter", "cover_letter"),
        ("Synthetic portfolio", "other"), ("Synthetic transcript of results", "other"),
    ]
    assert [item["title"] for item in body["meetings"]] == ["Synthetic phone screen", "Synthetic interview"]
    for item in body["documents"]:
        assert set(item) == LINKED_DOCUMENT_FIELDS
    for item in body["meetings"]:
        assert set(item) == LINKED_MEETING_FIELDS
    assert body["meetings"][0]["meeting_date"] == "2026-11-21"


def test_the_detail_tolerates_a_link_of_a_blank_or_unknown_kind_and_lists_it_after_the_four(session_client):
    """Benjamin's ruling (the repository root's C-12, "Addition, S2-5", "Ruled after the reviews"):
    a link whose kind is blank or not one of the four, which only a write that skips the routes can
    store, made the detail a 500. Now it is the 200; the link comes after every known kind, then by
    link time, then by id; and its kind is sent as stored, ``""`` when blank, as the detail sends
    any stored text. The phone's sync, which sends a blank one as null, is test_cr06_sync.py's."""
    application = make_application(session_client.user)
    expected = link_documents_of_known_and_strange_kinds(application)

    response = session_client.client.get(detail_url(application.pk))

    assert response.status_code == 200, response.content
    assert [(item["document_id"], item["kind"]) for item in response.json()["documents"]] == [
        (str(link.document_id), link.kind) for link in expected
    ]
    assert response.json()["documents"][-1]["kind"] == ""


def test_the_detail_never_carries_a_path_a_hash_or_any_text(session_client):
    user = session_client.user
    application = make_application(user)
    document = make_document(user, content_hash="ab" * 32)
    Document.objects.filter(pk=document.pk).update(file_path="documents/synthetic/ad.txt")
    meeting = make_meeting()
    link(session_client.client, application, document, APPLICATION_DOCUMENT_JOB_AD)
    link_by_route(session_client.client, application, meeting)
    raw = session_client.client.get(detail_url(application.pk)).content.decode()
    for trace in ("ab" * 32, "documents/synthetic/ad.txt", "SYNTHETIC JOB AD", "SYNTHETIC CALL NOTES",
                  "file_path", "content_hash", "transcript", "extracted_text"):
        assert trace not in raw, trace


@pytest.mark.parametrize(
    "body, field",
    [
        ({"kind": "other"}, "document"),
        ({"document": None, "kind": "other"}, "document"),
        ({"document": "not-an-id", "kind": "other"}, "document"),
        ({"document": 5, "kind": "other"}, "document"),
        ({"document": True, "kind": "other"}, "document"),
        ({"document": "PLACEHOLDER"}, "kind"),
        ({"document": "PLACEHOLDER", "kind": "Job ad"}, "kind"),
        ({"document": "PLACEHOLDER", "kind": "JOB_AD"}, "kind"),
        ({"document": "PLACEHOLDER", "kind": ""}, "kind"),
    ],
    ids=["no document", "null document", "malformed id", "a number", "true", "no kind", "unknown kind",
         "kind in the wrong case", "blank kind"],
)
def test_an_invalid_link_body_is_400_and_nothing_is_written(session_client, body, field):
    application = make_application(session_client.user)
    document = make_document(session_client.user)
    body = {key: (str(document.pk) if value == "PLACEHOLDER" else value) for key, value in body.items()}
    before = snapshot()
    response = session_client.client.post(documents_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert set(response.json()) == {field}
    assert snapshot() == before


@pytest.mark.parametrize("field", ["document", "kind"])
def test_a_lone_surrogate_is_refused_without_repeating_it(session_client, field):
    application = make_application(session_client.user)
    document = make_document(session_client.user)
    values = {"document": f'"{document.pk}"', "kind": '"other"'}
    values[field] = '"abc\\ud800"'
    response = session_client.client.post(
        documents_url(application.pk), data='{"document": %s, "kind": %s}' % (values["document"], values["kind"]),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.json() == {field: [NOT_AN_ID_MESSAGE if field == "document" else NOT_A_CHOICE_MESSAGE]}


def test_a_body_that_is_not_an_object_is_400(session_client):
    application = make_application(session_client.user)
    response = session_client.client.post(documents_url(application.pk), ["x"], format="json")
    assert response.status_code == 400
    assert response.json() == {"non_field_errors": ["Invalid data. Expected a dictionary, but got list."]}


def test_an_unknown_document_is_the_applications_404(session_client):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(
        documents_url(application.pk), {"document": str(uuid.uuid4()), "kind": "other"}, format="json"
    )
    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert snapshot() == before


def test_a_bad_body_is_the_400_before_an_unknown_document_is_the_404(session_client):
    """The body is read before the document is looked up: with both wrong, the reply is the 400,
    keyed on the field, and it says nothing about the document."""
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(
        documents_url(application.pk), {"document": str(uuid.uuid4()), "kind": "Job ad"}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"kind": [NOT_A_CHOICE_MESSAGE]}
    meeting_reply = session_client.client.post(meetings_url(application.pk), {"meeting": 7}, format="json")
    assert meeting_reply.status_code == 400
    assert meeting_reply.json() == {"meeting": [NOT_AN_ID_MESSAGE]}
    assert snapshot() == before


def test_a_document_linked_already_is_409_whatever_kind_is_sent(session_client):
    user = session_client.user
    application = make_application(user)
    document = make_document(user)
    assert link(session_client.client, application, document, APPLICATION_DOCUMENT_RESUME).status_code == 201
    before = snapshot()
    for kind in APPLICATION_DOCUMENT_KINDS:
        response = link(session_client.client, application, document, kind)
        assert response.status_code == 409
        assert response.json() == {"detail": DOCUMENT_ALREADY_LINKED_MESSAGE, "code": DOCUMENT_ALREADY_LINKED_CODE}
    assert snapshot() == before


@pytest.mark.parametrize("kind", SNAPSHOT_DOCUMENT_KINDS)
def test_a_second_document_of_a_snapshot_kind_is_409_with_its_own_code(session_client, kind):
    user = session_client.user
    application = make_application(user)
    assert link(session_client.client, application, make_document(user, title="Synthetic one"), kind).status_code == 201
    second = make_document(user, title="Synthetic two")
    before = snapshot()  # since S2-3b it holds the refused document's visibility too: not narrowed
    response = link(session_client.client, application, second, kind)
    assert response.status_code == 409
    assert response.json() == {"detail": KIND_ALREADY_LINKED_MESSAGE.format(kind=kind), "code": f"{kind}_already_linked"}
    assert snapshot() == before


def test_each_snapshot_kind_has_a_named_already_linked_code():
    """S2-3c: each snapshot kind's 409 code is a named constant, so the web app's copy can be held
    equal to it by name. A snapshot kind added without one fails here, rather than as a KeyError, a
    500, on the link route."""
    assert set(KIND_ALREADY_LINKED_CODES) == set(SNAPSHOT_DOCUMENT_KINDS)
    for kind, code in KIND_ALREADY_LINKED_CODES.items():
        assert code == f"{kind}_already_linked", kind
    assert (JOB_AD_ALREADY_LINKED_CODE, RESUME_ALREADY_LINKED_CODE, COVER_LETTER_ALREADY_LINKED_CODE) == (
        KIND_ALREADY_LINKED_CODES[APPLICATION_DOCUMENT_JOB_AD], KIND_ALREADY_LINKED_CODES[APPLICATION_DOCUMENT_RESUME],
        KIND_ALREADY_LINKED_CODES[APPLICATION_DOCUMENT_COVER_LETTER],
    )


def test_any_number_of_other_documents_may_be_linked(session_client):
    user = session_client.user
    application = make_application(user)
    for number in range(4):
        document = make_document(user, title=f"Synthetic other {number}")
        assert link(session_client.client, application, document).status_code == 201
    assert application.document_links.count() == 4


@pytest.mark.parametrize("kind", [APPLICATION_DOCUMENT_RESUME, APPLICATION_DOCUMENT_COVER_LETTER])
def test_a_missing_resume_or_cover_letter_may_be_added_after_applied(session_client, kind):
    """Ruling 2: the lock is on removing, not on adding what was left out."""
    application, _ad = applied(session_client.user)
    response = link(session_client.client, application, make_document(session_client.user, title="Synthetic late"), kind)
    assert response.status_code == 201


def test_the_fiftieth_document_is_accepted_and_the_next_refused_before_the_body_is_read(session_client):
    """The cap's boundary and its place in the order: the 51st link is the 409, and so is an
    invalid body or an unknown document at the cap. One request at a time: that two links at once
    cannot both take the last place rests on the application's row lock, which this test does not
    race."""
    user = session_client.user
    application = make_application(user)
    for number in range(MAXIMUM_DOCUMENTS_PER_APPLICATION - 1):
        link_document_without_narrowing(application, make_document(user, title=f"Synthetic {number}"), APPLICATION_DOCUMENT_OTHER)
    assert link(session_client.client, application, make_document(user, title="Synthetic last")).status_code == 201

    over = make_document(user, title="Synthetic over")
    before = snapshot()  # since S2-3b it holds the refused document's visibility too: not narrowed
    refused = link(session_client.client, application, over)
    assert refused.status_code == 409
    assert refused.json() == {"detail": TOO_MANY_DOCUMENTS_MESSAGE, "code": TOO_MANY_DOCUMENTS_CODE}
    for invalid in ({}, {"document": "x", "kind": "y"}, ["x"]):
        response = session_client.client.post(documents_url(application.pk), invalid, format="json")
        assert response.status_code == 409, invalid
        assert response.json()["code"] == TOO_MANY_DOCUMENTS_CODE
    unknown = session_client.client.post(documents_url(application.pk), {"document": str(uuid.uuid4()), "kind": "other"},
                                         format="json")
    assert unknown.status_code == 409
    assert snapshot() == before


def test_someone_elses_full_application_is_404_not_409(session_client, employee, administrator):
    someone_else = administrator if session_client.user == employee else employee
    theirs = make_application(someone_else)
    for number in range(MAXIMUM_DOCUMENTS_PER_APPLICATION):
        link_document_without_narrowing(theirs, make_document(someone_else, title=f"Synthetic {number}"), APPLICATION_DOCUMENT_OTHER)
    response = link(session_client.client, theirs, make_document(session_client.user, title="Synthetic mine"))
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


# --- DELETE /api/applications/{id}/documents/{document_id} ---------------------------------------------


@pytest.mark.parametrize("kind", APPLICATION_DOCUMENT_KINDS)
def test_in_draft_any_link_is_removed_and_the_document_stays(session_client, kind):
    user = session_client.user
    application = make_application(user)
    document = make_document(user)
    link_document_without_narrowing(application, document, kind)

    response = session_client.client.delete(document_url(application.pk, document.pk))

    assert response.status_code == 204
    assert response.content == b""
    assert not application.document_links.exists()
    assert Document.objects.filter(pk=document.pk).exists()


@pytest.mark.parametrize("status", [s for s in APPLICATION_STATUS_VALUES if s != APPLICATION_DRAFT])
@pytest.mark.parametrize("kind", SNAPSHOT_DOCUMENT_KINDS)
def test_outside_draft_a_snapshot_link_is_locked(session_client, status, kind):
    """Ruling 2, at every status but Draft, for each snapshot kind."""
    user = session_client.user
    application = make_application(user)
    document = make_document(user)
    link_document_without_narrowing(application, document, kind)
    if status == APPLICATION_APPLIED and kind != APPLICATION_DOCUMENT_JOB_AD:
        link_job_ad(application, title="Synthetic ad")  # Applied needs one; a job_ad link is its own
    application.change_status(status, changed_by=user)
    before = snapshot()

    response = session_client.client.delete(document_url(application.pk, document.pk))

    assert response.status_code == 409
    assert response.json() == {"detail": SNAPSHOT_LOCKED_MESSAGE, "code": SNAPSHOT_LOCKED_CODE}
    assert snapshot() == before


def test_outside_draft_an_other_link_is_removed(session_client):
    application, _ad = applied(session_client.user)
    document = make_document(session_client.user, title="Synthetic portfolio")
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    assert session_client.client.delete(document_url(application.pk, document.pk)).status_code == 204
    assert application.document_links.count() == 1  # the job ad, still there


def test_back_in_draft_the_snapshot_unlocks(session_client):
    """The lock is only as firm as the status (C-13: any status may follow any other); the history
    records the move back."""
    user = session_client.user
    application, ad = applied(user)
    client = session_client.client
    assert client.delete(document_url(application.pk, ad.document_id)).status_code == 409
    assert client.post(status_url(application.pk), {"status": APPLICATION_DRAFT}, format="json").status_code == 200
    assert client.delete(document_url(application.pk, ad.document_id)).status_code == 204
    assert [event.to_status for event in application.status_events.all()][-2:] == [APPLICATION_APPLIED, APPLICATION_DRAFT]


def test_a_document_not_linked_to_this_application_is_404(session_client):
    user = session_client.user
    application = make_application(user)
    elsewhere = make_application(user, employer="Sample Freight Co")
    document = make_document(user)
    link_document_without_narrowing(elsewhere, document, APPLICATION_DOCUMENT_OTHER)
    before = snapshot()
    for document_id in (document.pk, uuid.uuid4()):
        response = session_client.client.delete(document_url(application.pk, document_id))
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert snapshot() == before


def test_unlinking_an_id_that_names_no_link_on_an_applied_application_is_404(session_client):
    """Outside Draft, an id that names no link is the 404, never the lock's 409: there is no link
    to be locked."""
    application, _ad = applied(session_client.user)
    response = session_client.client.delete(document_url(application.pk, uuid.uuid4()))
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_a_locked_job_ad_the_owner_can_no_longer_read_is_the_404_not_the_lock(employee_client, employee):
    """The 404 comes before the lock: an Applicant owner's job ad, linked, marked Applied and then
    narrowed to Administrators, answers its removal with the 404 a link that does not exist gets,
    byte for byte, and not 409 snapshot_locked, which would say the link, and so the document, is
    still there. Nothing is written."""
    application, ad = applied(employee)
    document = ad.document
    document.visible_to_roles = [ADMINISTRATOR_ROLE_NAME]
    document.save()
    before = snapshot()

    hidden = employee_client.delete(document_url(application.pk, document.pk))
    nothing = employee_client.delete(document_url(application.pk, uuid.uuid4()))

    assert hidden.status_code == nothing.status_code == 404
    assert hidden.content == nothing.content
    assert snapshot() == before


def test_the_same_locked_job_ad_read_by_an_administrator_owner_is_409_snapshot_locked(administrator_client, administrator):
    """The mirror: an Administrator owner still reads the narrowed ad, so the link is there to them
    and its removal meets the lock."""
    application, ad = applied(administrator)
    document = ad.document
    document.visible_to_roles = [ADMINISTRATOR_ROLE_NAME]
    document.save()
    before = snapshot()

    response = administrator_client.delete(document_url(application.pk, document.pk))

    assert response.status_code == 409
    assert response.json() == {"detail": SNAPSHOT_LOCKED_MESSAGE, "code": SNAPSHOT_LOCKED_CODE}
    assert snapshot() == before


# --- POST /api/applications/{id}/meetings and DELETE .../meetings/{meeting_id} ------------------------


def test_a_meeting_is_linked_and_the_reply_is_the_link_as_the_detail_lists_it(session_client):
    application = make_application(session_client.user)
    meeting = make_meeting()

    response = link_by_route(session_client.client, application, meeting)

    assert response.status_code == 201
    body = response.json()
    assert set(body) == LINKED_MEETING_FIELDS
    assert (body["meeting_id"], body["title"], body["meeting_date"]) == (str(meeting.pk), meeting.title, "2026-11-25")
    assert session_client.client.get(detail_url(application.pk)).json()["meetings"] == [body]


def test_a_meeting_linked_already_is_409(session_client):
    application = make_application(session_client.user)
    meeting = make_meeting()
    assert link_by_route(session_client.client, application, meeting).status_code == 201
    before = snapshot()
    response = link_by_route(session_client.client, application, meeting)
    assert response.status_code == 409
    assert response.json() == {"detail": MEETING_ALREADY_LINKED_MESSAGE, "code": MEETING_ALREADY_LINKED_CODE}
    assert snapshot() == before


def test_one_meeting_may_be_linked_to_applications_of_two_owners(session_client, employee, administrator):
    """No uniqueness across applications (C-14): the second owner's link is accepted and the first
    owner's stays. Since S2-3b (C-15) the second link narrows the meeting to its owner's role. From
    an Applicant session that changes nothing anyone reads: the meeting was the Applicant role's, and
    Administrators read Applicant material. From an Administrator session it narrows the meeting to
    Administrators, and the Applicant owner's link becomes one they can no longer read
    (test_c15_owner_only.py has the consequences)."""
    someone_else = administrator if session_client.user == employee else employee
    meeting = make_meeting()
    link_meeting_without_narrowing(make_application(someone_else), meeting)
    response = link_by_route(session_client.client, make_application(session_client.user), meeting)
    assert response.status_code == 201
    assert ApplicationMeeting.objects.filter(meeting=meeting).count() == 2
    meeting.refresh_from_db()
    assert meeting.visible_to_roles == [session_client.role_name]


@pytest.mark.parametrize(
    "body", [{}, {"meeting": None}, {"meeting": "nope"}, {"meeting": 7}, ["x"]],
    ids=["no meeting", "null", "malformed id", "a number", "not an object"],
)
def test_an_invalid_meeting_body_is_400(session_client, body):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(meetings_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert snapshot() == before


def test_an_unknown_meeting_is_the_applications_404(session_client):
    application = make_application(session_client.user)
    response = session_client.client.post(meetings_url(application.pk), {"meeting": str(uuid.uuid4())}, format="json")
    assert response.status_code == 404
    assert response.json() == NOT_FOUND


def test_the_meeting_cap_comes_before_the_body(session_client):
    application = make_application(session_client.user)
    meetings = Meeting.objects.bulk_create([
        Meeting(title=f"Synthetic call {number}", meeting_date=datetime.date(2026, 11, 20),
                transcript_text="SYNTHETIC.", visible_to_roles=[APPLICANT_ROLE_NAME])
        for number in range(MAXIMUM_MEETINGS_PER_APPLICATION - 1)
    ])
    ApplicationMeeting.objects.bulk_create([ApplicationMeeting(application=application, meeting=m) for m in meetings])
    assert link_by_route(session_client.client, application, make_meeting(title="Synthetic last")).status_code == 201
    over = make_meeting(title="Synthetic over")
    before = snapshot()  # since S2-3b it holds the refused meeting's visibility too: not narrowed
    for body in ({"meeting": str(over.pk)}, {}):
        response = session_client.client.post(meetings_url(application.pk), body, format="json")
        assert response.status_code == 409
        assert response.json() == {"detail": TOO_MANY_MEETINGS_MESSAGE, "code": TOO_MANY_MEETINGS_CODE}
    assert snapshot() == before


@pytest.mark.parametrize("status", APPLICATION_STATUS_VALUES)
def test_a_meeting_link_is_removed_at_any_status_and_the_meeting_stays(session_client, status):
    user = session_client.user
    application = make_application(user)
    link_job_ad(application)
    meeting = make_meeting()
    link_meeting_without_narrowing(application, meeting)
    application.change_status(status, changed_by=user)

    response = session_client.client.delete(meeting_url(application.pk, meeting.pk))

    assert response.status_code == 204
    assert not application.meeting_links.exists()
    assert Meeting.objects.filter(pk=meeting.pk).exists()


def test_a_meeting_not_linked_to_this_application_is_404(session_client):
    application = make_application(session_client.user)
    meeting = make_meeting()
    link_meeting_without_narrowing(make_application(session_client.user, employer="Sample Freight Co"), meeting)
    before = snapshot()
    for meeting_id in (meeting.pk, uuid.uuid4()):
        response = session_client.client.delete(meeting_url(application.pk, meeting_id))
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert snapshot() == before


# --- Deleting a linked document or meeting through the platform's routes (ruling 3) -------------------


def test_deleting_a_linked_document_through_its_route_removes_the_link_and_keeps_the_status(administrator_client, administrator, employee):
    """manage_documents is the Administrator's, so the Administrator deletes. The link on the
    Administrator's own application and the one on an Applicant's both go, neither application's
    status changes, and the delete's reply is the platform's own 204."""
    own, ad = applied(administrator)
    employees = make_application(employee)
    link_document_without_narrowing(employees, ad.document, APPLICATION_DOCUMENT_OTHER)

    response = administrator_client.delete(f"/api/documents/{ad.document_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert not ApplicationDocument.objects.filter(document_id=ad.document_id).exists()
    assert Application.objects.get(pk=own.pk).status == APPLICATION_APPLIED
    assert administrator_client.get(detail_url(own.pk)).json()["documents"] == []


def test_deleting_a_linked_meeting_through_its_route_removes_the_link(administrator_client, administrator, employee):
    meeting = make_meeting()
    own = make_application(administrator)
    link_meeting_without_narrowing(own, meeting)
    link_meeting_without_narrowing(make_application(employee), meeting)

    response = administrator_client.delete(f"/api/meetings/{meeting.pk}")

    assert response.status_code == 204
    assert not ApplicationMeeting.objects.exists()
    assert administrator_client.get(detail_url(own.pk)).json()["meetings"] == []


def test_the_employee_owner_sees_the_link_go_with_the_document(employee_client, employee, administrator_client):
    application = make_application(employee)
    document = make_document(employee)
    assert link(employee_client, application, document, APPLICATION_DOCUMENT_RESUME).status_code == 201
    assert administrator_client.delete(f"/api/documents/{document.pk}").status_code == 204
    assert employee_client.get(detail_url(application.pk)).json()["documents"] == []


def test_deleting_an_application_through_its_route_removes_its_links_and_nothing_else(session_client):
    """C-13 warned that a protected link would make this route a 500: the link's foreign key to the
    application cascades, at any status, a locked snapshot included."""
    user = session_client.user
    application, ad = applied(user)
    meeting = make_meeting()
    link_meeting_without_narrowing(application, meeting)

    response = session_client.client.delete(detail_url(application.pk))

    assert response.status_code == 204
    assert not ApplicationDocument.objects.exists()
    assert not ApplicationMeeting.objects.exists()
    assert Document.objects.filter(pk=ad.document_id).exists()
    assert Meeting.objects.filter(pk=meeting.pk).exists()


def test_the_platforms_document_and_meeting_replies_gain_no_application_field(session_client):
    """No reply about a document or meeting says whether it is linked: the same keys and no
    application id, linked or not."""
    user = session_client.user
    application = make_application(user)
    linked_document, bare_document = make_document(user), make_document(user, title="Synthetic bare")
    linked_meeting, bare_meeting = make_meeting(), make_meeting(title="Synthetic bare call")
    link_document_without_narrowing(application, linked_document, APPLICATION_DOCUMENT_JOB_AD)
    link_meeting_without_narrowing(application, linked_meeting)
    client = session_client.client
    for linked_url, bare_url in (
        (f"/api/documents/{linked_document.pk}", f"/api/documents/{bare_document.pk}"),
        (f"/api/meetings/{linked_meeting.pk}", f"/api/meetings/{bare_meeting.pk}"),
    ):
        linked, bare = client.get(linked_url), client.get(bare_url)
        assert linked.status_code == bare.status_code == 200
        assert set(linked.json()) == set(bare.json())
        assert str(application.pk) not in linked.content.decode()
    for listing in ("/api/documents", "/api/meetings", "/api/dashboard"):
        assert str(application.pk) not in client.get(listing).content.decode()


# --- The "applications" throttle and CSRF ------------------------------------------------------------


def test_the_link_routes_share_the_budget_cr01s_writes_spend(session_client):
    """Each link route is throttled in the one "applications" scope: once S2-2's writes have spent
    the budget (refused ones count, the rate being checked first), every link route is 429, and
    nothing is written."""
    user = session_client.user
    application = make_application(user)
    document, meeting = make_document(user), make_meeting()
    linked_document, linked_meeting = make_document(user, title="Synthetic linked"), make_meeting(title="Synthetic linked call")
    link_document_without_narrowing(application, linked_document, APPLICATION_DOCUMENT_OTHER)
    link_meeting_without_narrowing(application, linked_meeting)
    client = session_client.client
    for number in range(APPLICATION_LIMIT):
        assert client.patch(detail_url(uuid.uuid4()), {"notes": "x"}, format="json").status_code == 404, number
    before = snapshot()

    for response in (
        link(client, application, document),
        client.delete(document_url(application.pk, linked_document.pk)),
        link_by_route(client, application, meeting),
        client.delete(meeting_url(application.pk, linked_meeting.pk)),
    ):
        assert response.status_code == 429
        assert int(response["Retry-After"]) > 0
    assert snapshot() == before


def test_link_writes_spend_the_budget_cr01s_writes_share(session_client):
    user = session_client.user
    application = make_application(user)
    client = session_client.client
    for number in range(APPLICATION_LIMIT):
        assert link(client, application, make_document(user, title=f"Synthetic {number}")).status_code == 201
    assert client.patch(detail_url(application.pk), {"notes": "One more."}, format="json").status_code == 429


@pytest.mark.parametrize("route", list(LINK_ROUTES))
def test_a_link_write_from_a_session_needs_the_csrf_token(session_client, route):
    user = session_client.user
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    assert client.get("/api/auth/me").status_code == 200
    token = client.cookies[settings.CSRF_COOKIE_NAME].value
    application = make_application(user)
    target = make_document(user) if TARGET_OF[route] == "document" else make_meeting()
    if route.startswith("DELETE /api/applications/{id}/documents"):
        link_document_without_narrowing(application, target, APPLICATION_DOCUMENT_OTHER)
    elif route.startswith("DELETE /api/applications/{id}/meetings"):
        link_meeting_without_narrowing(application, target)
    before = snapshot()

    refused = send_link(client, route, application.pk, target.pk, body=body_for(route, target.pk))
    assert refused.status_code == 403
    assert "CSRF" in refused.json()["detail"]
    assert snapshot() == before

    method, address = LINK_ROUTES[route]
    url = address(application.pk, target.pk)
    body = body_for(route, target.pk)
    accepted = (getattr(client, method)(url, body, format="json", HTTP_X_CSRFTOKEN=token) if body is not None
                else getattr(client, method)(url, HTTP_X_CSRFTOKEN=token))
    assert accepted.status_code in (201, 204)


def test_the_list_route_is_unchanged(session_client):
    application = make_application(session_client.user)
    link_job_ad(application)
    link_meeting_without_narrowing(application, make_meeting())
    (item,) = session_client.client.get(LIST_URL).json()
    assert set(item) == set(APPLICATION_FIELDS)


def test_a_job_ad_linked_after_interview_without_one_is_locked_at_once(session_client):
    """Ruling 4 with ruling 2: a Draft moved straight to Interview needs no ad; a job ad linked then
    is accepted, and its removal is the 409 snapshot_locked at once, as any snapshot link's is
    outside Draft."""
    user = session_client.user
    application = make_application(user)
    application.change_status(APPLICATION_INTERVIEW, changed_by=user)
    ad = make_document(user)
    assert link(session_client.client, application, ad, APPLICATION_DOCUMENT_JOB_AD).status_code == 201
    response = session_client.client.delete(document_url(application.pk, ad.pk))
    assert response.status_code == 409
    assert response.json()["code"] == SNAPSHOT_LOCKED_CODE
    assert Application.objects.get(pk=application.pk).status == APPLICATION_INTERVIEW
