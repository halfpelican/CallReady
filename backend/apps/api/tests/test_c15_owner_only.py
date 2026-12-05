"""C-15 (S2-3b): linking a document or meeting to an application narrows it to the owner's role.

Benjamin's ruling of 1 December 2026: "Everything CallReady creates is visible to the owner role
only by default ... any Document or Meeting created through or linked to an application. Sharing
is always an explicit act. New CallReady code checks permissions, never role names." The link
routes narrow their target to the owner's role in the link's own transaction, through the model,
so every chunk is re-stamped (invariant 2); a link never widens, which is checked under the row
lock; narrowing that takes read access from any role needs the permission deleting the target
needs, after the scope's 404 (D-73's order), decided from the caller's role read once; a refused
link narrows nothing; nothing widens it back.

What these tests prove, from both roles:

- **An Applicant session gets nothing of an Administrator owner's linked material from the 14
  surfaces probed here** (``SURFACES``): the documents list, a document's detail, its download,
  browse with its tag facet, keyword search, the answer path, the knowledge map with its tag and
  attendee nodes, the map's evidence view, the dashboard, the meetings list, a meeting's detail,
  its summary, adding an action item to it, and a reopened conversation whose turn cited the
  material before the narrowing. Each probe has its mirror from the Administrator, who still
  reads the material, so a probe that showed nothing to anybody would fail. The platform's other
  document and meeting routes (reprocess, delete, FR-10's classification and tag routes, the
  action-item edit and delete) resolve their item through the same scoped lookups, and
  ``test_source_rows_fail_closed.py`` probes each of them against a source outside the caller's
  scope; they are not repeated here.
- **An Applicant owner's link narrows to the Applicant role and needs no permission**, and an
  Administrator still reads the material: the platform's effective roles (D-66; C-15, "cannot shut
  out an Administrator").
- The permission path and its order, the single role read, the guard against widening, refusals,
  unlinking, rollback, and three consequences C-15's brief names: a second owner of another role
  hiding the item from the first, an item on several of one owner's applications narrowed once,
  and the owner still reading what their link narrowed. The upload's duplicate check is pinned as
  the one platform route through which an Applicant still learns that owner-only bytes exist.

Every title and text is synthetic. The answer path runs on a stub service: no network, no key.
"""

import datetime
import hashlib
import uuid
from math import sqrt

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

import apps.ai
from apps.accounts.models import RolePermission
from apps.ai.base import EmbeddingResult, Statement, StatementList
from apps.ai.testing import STUB_EMBEDDING_MODEL
from apps.api.tests.cr01_routes import detail_url, snapshot, status_url
from apps.api.tests.cr02_routes import NOT_FOUND, document_url, documents_url, meeting_url, meetings_url
from apps.api.views import CanManageDocuments, CanManageMeetings
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import (
    link_document_without_narrowing,
    link_meeting_without_narrowing,
    make_application,
    make_document,
    make_meeting,
)
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_OTHER,
    MANAGE_DOCUMENTS_PERMISSION,
    MANAGE_MEETINGS_PERMISSION,
    MAXIMUM_DOCUMENTS_PER_APPLICATION,
    MAXIMUM_MEETINGS_PER_APPLICATION,
    RELEVANCE_THRESHOLD,
    SOURCE_TYPES,
)
from apps.documents.models import ContentChunk, ContentTag, Document, Tag
from apps.meetings.models import ActionItem, Meeting, MeetingAttendee, MeetingSummary
from apps.retrieval.models import AnswerCitation, Conversation, QueryLog
from conftest import FIXTURE_CORPUS

pytestmark = pytest.mark.django_db

DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
BOTH = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]
ADMINISTRATOR_ONLY = [ADMINISTRATOR_ROLE_NAME]

DOCUMENT_TITLE = "Synthetic resume for the Quokkaware analyst role"
DOCUMENT_DEPARTMENT = "Synthetic Talent Office"
DOCUMENT_TEXT = "SYNTHETIC RESUME. Built quokkaware dashboards for an invented freight company."
MEETING_TITLE = "Synthetic phone screen about Quokkaware"
MEETING_TEXT = "SYNTHETIC CALL NOTES. The recruiter asked about quokkaware and start dates."
SUMMARY_TEXT = "SYNTHETIC SUMMARY. The quokkaware screen went well."
SEARCH_TERM = "quokkaware"
QUESTION = "What did the quokkaware screen cover?"
PROJECT_TAG = "synthetic quokkaware project"
TOPIC_TAG = "synthetic quokkaware topic"
OBSERVER_NAME = "Synthetic Observer"
OBSERVER_ADDRESS = "synthetic.observer@example.com"
CLAIM = "The quokkaware screen covered start dates."

NEAREST = 0.95
assert RELEVANCE_THRESHOLD < NEAREST - 0.10


def _wide(*components):
    return list(components) + [0.0] * (settings.EMBEDDING_DIMENSION - len(components))


QUERY = _wide(1.0)


def _at_cosine(value):
    return _wide(value, sqrt(1.0 - value * value))


def chunk(source_type, source, index, text, cosine, *, ai_generated=False):
    """A chunk stamped from its source, as ingestion stamps it (D-17), embedded near the stub's
    query vector so the answer path would admit it."""
    return ContentChunk.objects.create(
        source_type=source_type, source_id=source.pk, chunk_index=index, chunk_text=text,
        embedding=_at_cosine(cosine), embedding_model=STUB_EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        visible_to_roles=list(source.visible_to_roles), ai_generated=ai_generated,
    )


class Material:
    """A document and a meeting visible to both roles, with what every platform surface reads."""

    def __init__(self, uploader):
        users = get_user_model().objects
        self.observer = users.create_user(OBSERVER_ADDRESS, None, name=OBSERVER_NAME)
        self.document = make_document(uploader, title=DOCUMENT_TITLE, text=DOCUMENT_TEXT,
                                      visible_to_roles=BOTH, department=DOCUMENT_DEPARTMENT)
        self.document.file_path.save("synthetic-resume.txt", ContentFile(DOCUMENT_TEXT.encode()), save=False)
        self.document.save(update_fields=["file_path"])
        self.meeting = make_meeting(title=MEETING_TITLE, visible_to_roles=BOTH)
        Meeting.objects.filter(pk=self.meeting.pk).update(transcript_text=MEETING_TEXT)
        self.chunks = [
            chunk(DOCUMENT_SOURCE_TYPE, self.document, 0, DOCUMENT_TEXT, NEAREST),
            chunk(MEETING_SOURCE_TYPE, self.meeting, 0, MEETING_TEXT, NEAREST - 0.05),
            # A summary passage: the meeting's source id, marked AI-generated (FR-16, D-125).
            chunk(MEETING_SOURCE_TYPE, self.meeting, 1, SUMMARY_TEXT, NEAREST - 0.08, ai_generated=True),
        ]
        MeetingSummary.objects.create(meeting=self.meeting, status="Ready", summary_text=SUMMARY_TEXT,
                                      generated_at=datetime.datetime(2026, 11, 25, 10, tzinfo=datetime.UTC))
        ActionItem.objects.create(meeting=self.meeting, description="SYNTHETIC: send the portfolio link.",
                                  origin="user", owner=uploader)
        MeetingAttendee.objects.create(meeting=self.meeting, user=self.observer)
        for name, dimension in ((PROJECT_TAG, "Project"), (TOPIC_TAG, "Topic")):
            tag, _ = Tag.objects.get_or_create(tag_name=name, dimension=dimension)
            ContentTag.objects.create(tag=tag, source_type=DOCUMENT_SOURCE_TYPE, source_id=self.document.pk,
                                      applied_by="user", confirmed=True)

    @property
    def traces(self):
        return (DOCUMENT_TITLE, DOCUMENT_DEPARTMENT, str(self.document.pk), MEETING_TITLE, str(self.meeting.pk))

    def disclosed_in(self, response, extra=()):
        raw = response.content.decode()
        return any(trace in raw for trace in (*self.traces, *extra))

    def stamps(self):
        return sorted(tuple(roles) for roles in ContentChunk.objects.filter(
            source_id__in=[self.document.pk, self.meeting.pk]).values_list("visible_to_roles", flat=True))


def link_by_route(client, application, material):
    """Link the material's document as a resume and its meeting, through the routes."""
    documents = client.post(documents_url(application.pk), {"document": str(material.document.pk), "kind": "resume"},
                            format="json")
    meetings = client.post(meetings_url(application.pk), {"meeting": str(material.meeting.pk)}, format="json")
    return documents, meetings


@pytest.fixture
def narrowed(administrator, administrator_client, employee):
    """An Administrator owner's application linking, through the routes, a document an Applicant
    uploaded and a meeting, both visible to both roles until then."""
    material = Material(employee)
    material.application = make_application(administrator)
    documents, meetings = link_by_route(administrator_client, material.application, material)
    assert (documents.status_code, meetings.status_code) == (201, 201)
    return material


# --- The narrowing itself ------------------------------------------------------------------------


def test_an_administrator_owners_link_narrows_both_and_every_chunk(narrowed):
    assert Document.objects.get(pk=narrowed.document.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert Meeting.objects.get(pk=narrowed.meeting.pk).visible_to_roles == ADMINISTRATOR_ONLY
    # The transcript's chunk, the document's and the summary passage alike.
    assert narrowed.stamps() == [tuple(ADMINISTRATOR_ONLY)] * 3


def test_an_employee_owners_link_narrows_to_the_employee_role_with_no_permission(
    employee, employee_client, administrator_client
):
    """The Applicant role holds neither manage_documents nor manage_meetings, and needs neither:
    narrowing a both-roles source to the Applicant role takes access from no role, since
    Administrators read Applicant material (D-66). An Administrator then still reads both."""
    material = Material(employee)
    application = make_application(employee)

    documents, meetings = link_by_route(employee_client, application, material)

    assert (documents.status_code, meetings.status_code) == (201, 201)
    assert Document.objects.get(pk=material.document.pk).visible_to_roles == [APPLICANT_ROLE_NAME]
    assert Meeting.objects.get(pk=material.meeting.pk).visible_to_roles == [APPLICANT_ROLE_NAME]
    assert material.stamps() == [(APPLICANT_ROLE_NAME,)] * 3
    assert administrator_client.get(f"/api/documents/{material.document.pk}").status_code == 200
    assert administrator_client.get(f"/api/meetings/{material.meeting.pk}").status_code == 200
    assert material.disclosed_in(administrator_client.get("/api/search", {"q": SEARCH_TERM}))


def test_a_target_visible_to_exactly_the_owners_role_is_left_alone(administrator, administrator_client, employee):
    document = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    application = make_application(administrator)
    assert administrator_client.post(documents_url(application.pk), {"document": str(document.pk), "kind": "other"},
                                     format="json").status_code == 201
    assert Document.objects.get(pk=document.pk).visible_to_roles == ADMINISTRATOR_ONLY


# --- An Applicant session gets nothing of it, from any platform surface -------------------------------


class CitingService:
    """A stub provider: the question embeds to QUERY, and the reply cites the first passage given."""

    def embed(self, texts, *, input_type=None):
        return EmbeddingResult(vectors=[list(QUERY)], model=STUB_EMBEDDING_MODEL,
                               dimension=settings.EMBEDDING_DIMENSION)

    def generate_statements(self, question, passages):
        return StatementList(statements=[Statement(text="A grounded statement.", chunk_id=passages[0].chunk_id)])

    def health(self):  # pragma: no cover - the answer path does not ask
        raise AssertionError("not called")


def _lists(url, params=None, extra=()):
    def probe(client, material, monkeypatch):
        response = client.get(url, params or {})
        assert response.status_code == 200
        return material.disclosed_in(response, extra)

    return probe


def _found(url_of, method="get", body=None):
    def probe(client, material, monkeypatch):
        response = getattr(client, method)(url_of(material), body or {}, format="json")
        if response.streaming:
            b"".join(response.streaming_content)  # read to the end, closing the stored file
        return response.status_code != 404

    return probe


def _asks(client, material, monkeypatch):
    """Disclosed if the reply names a source, or if it is answered at all: the only passages that
    could ground an answer are the material's, so an answered reply means a passage of it reached
    the model and its statement reached the caller, which the platform's fail-closed Sources panel
    (D-53) would not show by name. That is the case a chunk left wide by a narrowing would make."""
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: CitingService())
    response = client.post("/api/ask", {"question": QUESTION}, format="json")
    assert response.status_code == 200
    return response.json()["answered"] is True or material.disclosed_in(response)


def _evidence(client, material, monkeypatch):
    asker = get_user_model().objects.create_user("synthetic.asker@example.com", None, name="Synthetic Asker")
    query = QueryLog.objects.create(user=asker, question=QUESTION, answer_text=CLAIM,
                                    retrieved_chunk_ids=[c.id for c in material.chunks], answered=True)
    for position, cited in enumerate(material.chunks):
        AnswerCitation.objects.create(query=query, chunk=cited, chunk_uuid=cited.id, statement_text=CLAIM,
                                      position=position)
    response = client.get("/api/knowledge-map/evidence")
    assert response.status_code == 200
    return material.disclosed_in(response, (CLAIM,))


def _reopens(client, material, monkeypatch):
    """FR-13's reopened thread (D-78), built as ``_evidence`` builds its record: the probing user's
    own conversation holding a turn answered before the narrowing, its verified statement citing
    each of the material's chunks. Disclosed if the claim, or a trace of a source, comes back."""
    user = get_user_model().objects.get(pk=client.session["_auth_user_id"])
    conversation = Conversation.objects.create(user=user, title="Synthetic thread")
    query = QueryLog.objects.create(user=user, conversation=conversation, question=QUESTION, answer_text=CLAIM,
                                    retrieved_chunk_ids=[c.id for c in material.chunks], answered=True,
                                    rejected_count=0)
    for position, cited in enumerate(material.chunks):
        AnswerCitation.objects.create(query=query, chunk=cited, chunk_uuid=cited.id, statement_text=CLAIM,
                                      position=position)
    response = client.get(f"/api/conversations/{conversation.pk}")
    assert response.status_code == 200
    return material.disclosed_in(response, (CLAIM,))


SURFACES = {
    "documents list": _lists("/api/documents"),
    "document detail": _found(lambda m: f"/api/documents/{m.document.pk}"),
    "document download": _found(lambda m: f"/api/documents/{m.document.pk}/download"),
    "documents browse": _lists("/api/documents/browse", extra=(PROJECT_TAG,)),
    "keyword search": _lists("/api/search", {"q": SEARCH_TERM}),
    "ask": _asks,
    "knowledge map": _lists("/api/knowledge-map", extra=(TOPIC_TAG, OBSERVER_NAME)),
    "knowledge map evidence": _evidence,
    "dashboard": _lists("/api/dashboard"),
    "meetings list": _lists("/api/meetings"),
    "meeting detail": _found(lambda m: f"/api/meetings/{m.meeting.pk}"),
    "meeting summary": _found(lambda m: f"/api/meetings/{m.meeting.pk}/summary"),
    "add an action item": _found(lambda m: f"/api/meetings/{m.meeting.pk}/action-items", "post",
                                 {"description": "SYNTHETIC: follow up."}),
    "reopened conversation": _reopens,
}


@pytest.mark.parametrize("surface", list(SURFACES))
def test_an_employee_session_gets_nothing_of_it(narrowed, employee_client, monkeypatch, surface):
    assert SURFACES[surface](employee_client, narrowed, monkeypatch) is False


@pytest.mark.parametrize("surface", list(SURFACES))
def test_the_administrator_still_reads_it_on_the_same_surface(narrowed, administrator_client, monkeypatch, surface):
    """The mirror, so a probe that disclosed nothing to anybody would fail."""
    assert SURFACES[surface](administrator_client, narrowed, monkeypatch) is True


def test_every_404_is_the_one_an_unknown_id_gets(narrowed, employee_client):
    for template in ("/api/documents/{}", "/api/documents/{}/download", "/api/meetings/{}",
                     "/api/meetings/{}/summary"):
        source_id = narrowed.document.pk if "documents" in template else narrowed.meeting.pk
        hidden = employee_client.get(template.format(source_id))
        unknown = employee_client.get(template.format(uuid.uuid4()))
        assert hidden.status_code == unknown.status_code == 404, template
        assert hidden.content == unknown.content, template


def test_the_administrators_application_stays_404_to_the_employee(narrowed, employee_client):
    application_id = narrowed.application.pk
    for response in (
        employee_client.get(detail_url(application_id)),
        employee_client.delete(document_url(application_id, narrowed.document.pk)),
        employee_client.delete(meeting_url(application_id, narrowed.meeting.pk)),
    ):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND


def test_the_upload_duplicate_check_still_tells_an_employee_the_bytes_exist(narrowed, employee_client, upload):
    """A known disclosure, pinned so that it stays known: FR-08's duplicate check compares content
    hashes across every scope, the existence oracle D-33 records and accepts. An Applicant who
    uploads the same bytes as an owner-only document gets the 409 and so learns that those bytes
    are stored. C-15 leaves the platform's upload route unchanged, so S2-3b cannot close it."""
    stored = (FIXTURE_CORPUS / "sample.txt").read_bytes()
    Document.objects.filter(pk=narrowed.document.pk).update(content_hash=hashlib.sha256(stored).hexdigest())
    response = employee_client.post(
        "/api/documents", {"file": upload("sample.txt"), "title": "Synthetic re-upload"}, format="multipart"
    )
    assert response.status_code == 409
    assert not narrowed.disclosed_in(response)


# --- The permission path ------------------------------------------------------------------------------


def revoke(role, permission_name):
    """The shipped seed gives no role the combination this needs, a role whose narrowing takes access
    from another while it lacks the delete permission, so the test builds it by changing
    role_permissions, as the platform's own permission tests do (test_rbac.py)."""
    RolePermission.objects.filter(role=role, permission__permission_name=permission_name).delete()


def test_narrowing_that_takes_access_needs_manage_documents(
    administrator, administrator_client, administrator_role, employee
):
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    document = make_document(employee, visible_to_roles=BOTH)
    application = make_application(administrator)
    before = snapshot()

    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "resume"}, format="json")

    assert response.status_code == 403
    assert response.json() == {"detail": CanManageDocuments.message}
    assert snapshot() == before


def test_narrowing_that_takes_access_needs_manage_meetings(
    administrator, administrator_client, administrator_role
):
    revoke(administrator_role, MANAGE_MEETINGS_PERMISSION)
    meeting = make_meeting(visible_to_roles=BOTH)
    application = make_application(administrator)
    before = snapshot()

    response = administrator_client.post(meetings_url(application.pk), {"meeting": str(meeting.pk)}, format="json")

    assert response.status_code == 403
    assert response.json() == {"detail": CanManageMeetings.message}
    assert snapshot() == before


def test_without_the_permission_a_narrowing_that_takes_nothing_still_links(
    administrator, administrator_client, administrator_role, employee
):
    """The permission is asked only when a role would lose access: a target already the owner's
    role's links without it."""
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    revoke(administrator_role, MANAGE_MEETINGS_PERMISSION)
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    meeting = make_meeting(visible_to_roles=ADMINISTRATOR_ONLY)
    documents = administrator_client.post(documents_url(application.pk),
                                          {"document": str(document.pk), "kind": "other"}, format="json")
    meetings = administrator_client.post(meetings_url(application.pk), {"meeting": str(meeting.pk)}, format="json")
    assert (documents.status_code, meetings.status_code) == (201, 201)


def test_the_scopes_404_comes_before_the_403(employee, employee_client, monkeypatch):
    """D-73's order: a target outside the caller's scope is the 404, whatever the permission would
    say. With the shipped mapping no target outside a caller's scope could need the permission, so
    the test makes every narrowing count as taking access from a role. The Applicant holds neither
    delete permission: a target they read is then the 403, and one they cannot read is still the
    404, the body an unknown id gets, so the 403 never says that a hidden target exists."""
    import apps.api.application_views as application_views

    monkeypatch.setattr(application_views, "roles_losing_read_access", lambda current, narrowed: ["a role"])
    application = make_application(employee)
    readable = make_document(employee, visible_to_roles=BOTH)
    hidden = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    before = snapshot()

    def link_it(document_id):
        return employee_client.post(documents_url(application.pk), {"document": str(document_id), "kind": "other"},
                                    format="json")

    assert link_it(readable.pk).status_code == 403
    hidden_reply, unknown_reply = link_it(hidden.pk), link_it(uuid.uuid4())
    assert hidden_reply.status_code == unknown_reply.status_code == 404
    assert hidden_reply.content == unknown_reply.content
    assert snapshot() == before


def test_the_narrowings_403_comes_before_the_links_own_409(
    administrator, administrator_client, administrator_role, employee
):
    """A document already on the application, set down without narrowing so it is still visible to
    both roles: re-linking it would narrow it and take access from Applicants, so without the
    permission the reply is the 403, not 409 document_already_linked."""
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    before = snapshot()
    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "other"}, format="json")
    assert response.status_code == 403
    assert response.json() == {"detail": CanManageDocuments.message}
    assert snapshot() == before


def test_the_caps_409_comes_before_the_narrowings_403(
    administrator, administrator_client, administrator_role, employee
):
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    application = make_application(administrator)
    for number in range(MAXIMUM_DOCUMENTS_PER_APPLICATION):
        link_document_without_narrowing(
            application, make_document(employee, title=f"Synthetic {number}", visible_to_roles=ADMINISTRATOR_ONLY),
            APPLICATION_DOCUMENT_OTHER,
        )
    document = make_document(employee, title="Synthetic one more", visible_to_roles=BOTH)
    before = snapshot()
    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "other"}, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "too_many_documents"
    assert snapshot() == before


# --- One role read per link request, and the guard behind it -------------------------------------------


def change_role_after_authentication(monkeypatch, user, role):
    """Make the caller's role in the database differ from the one their request was authenticated
    with: the user row is changed just after the session is authenticated, so ``request.user``
    carries the old ``role_id`` and the users row the new one."""
    from apps.api.authentication import SessionAuthentication

    authenticate = SessionAuthentication.authenticate

    def then_change(self, request):
        result = authenticate(self, request)
        get_user_model().objects.filter(pk=user.pk).update(role=role)
        return result

    monkeypatch.setattr(SessionAuthentication, "authenticate", then_change)


def test_the_permission_is_decided_on_the_role_read_at_the_top_not_at_authentication(
    employee, employee_client, administrator_role, monkeypatch
):
    """The request is authenticated as an Applicant, who lacks manage_documents, and the users row
    then says Administrator. The route's single read sees the Administrator: its scope, its
    narrowed list and its permission decision all follow, so the link is made and the document
    narrowed to Administrators. Decided on the authentication-time role it would be the 403."""
    application = make_application(employee)
    document = make_document(employee, visible_to_roles=BOTH)
    change_role_after_authentication(monkeypatch, employee, administrator_role)

    response = employee_client.post(documents_url(application.pk), {"document": str(document.pk), "kind": "other"},
                                    format="json")

    assert response.status_code == 201
    assert Document.objects.get(pk=document.pk).visible_to_roles == ADMINISTRATOR_ONLY


def test_the_narrowed_list_is_the_role_read_at_the_top(administrator, administrator_client, employee_role,
                                                       employee, monkeypatch):
    """The other way round: authenticated as an Administrator, read as an Applicant. The narrowed
    list is the Applicant role's, and no permission is asked, since nobody loses access."""
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    change_role_after_authentication(monkeypatch, administrator, employee_role)

    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "other"}, format="json")

    assert response.status_code == 201
    assert Document.objects.get(pk=document.pk).visible_to_roles == [APPLICANT_ROLE_NAME]


def test_a_demotion_during_the_request_cannot_make_the_link_widen(
    administrator, administrator_client, employee_role, employee, monkeypatch
):
    """The race the review found, after the fix: an Administrator links an Administrator-only
    document, and another Administrator demotes them to Applicant between the route's role read and
    the narrowing (here, just before ``link_document`` runs). Every decision was made on the single
    read, so the narrowed list is still the Administrator role's: the document stays
    Administrator-only, its chunk unchanged, and no Applicant reads it. Before the fix the narrowing
    re-read the role, found the Employee, and rewrote the document to the Employee role. The reply
    is the 201 the role as read earns: the guard has nothing to refuse, because nothing widens."""
    import apps.api.application_views as application_views

    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    chunk(DOCUMENT_SOURCE_TYPE, document, 0, "SYNTHETIC.", 0.5)
    real_link_document = application_views.link_document

    def demoted_first(*args, **kwargs):
        get_user_model().objects.filter(pk=administrator.pk).update(role=employee_role)
        return real_link_document(*args, **kwargs)

    monkeypatch.setattr(application_views, "link_document", demoted_first)
    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "other"}, format="json")

    assert response.status_code == 201
    assert Document.objects.get(pk=document.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert list(ContentChunk.objects.filter(source_id=document.pk).values_list("visible_to_roles", flat=True)) == [
        ADMINISTRATOR_ONLY
    ]


@pytest.mark.parametrize("target", ["document", "meeting"])
def test_a_narrowing_the_guard_refuses_is_the_scopes_404_and_rolls_everything_back(
    employee, employee_client, monkeypatch, target
):
    """The guard cannot fire through the routes with the shipped mapping, since every decision uses
    the one role read, so this test makes it refuse to show what the routes then answer: the
    scope's own 404, byte for byte the unknown id's, never a 500, and nothing kept. For the
    document the request has, by then, removed a hidden holder in a Draft (C-14); that removal is
    rolled back with the rest."""
    from apps.applications import links

    application = make_application(employee)
    if target == "document":
        hidden_holder = make_document(employee, title="Synthetic hidden ad", visible_to_roles=ADMINISTRATOR_ONLY)
        link_document_without_narrowing(application, hidden_holder, APPLICATION_DOCUMENT_JOB_AD)
        source = make_document(employee, title="Synthetic new ad", visible_to_roles=BOTH)
        url, body = documents_url(application.pk), {"document": str(source.pk), "kind": "job_ad"}
        unknown_body = {"document": str(uuid.uuid4()), "kind": "job_ad"}
    else:
        source = make_meeting(title="Synthetic call", visible_to_roles=BOTH)
        url, body = meetings_url(application.pk), {"meeting": str(source.pk)}
        unknown_body = {"meeting": str(uuid.uuid4())}
    chunk(target, source, 0, "SYNTHETIC.", 0.5)
    monkeypatch.setattr(links, "roles_gaining_read_access", lambda current, narrowed: ["a role"])
    before = snapshot()

    refused = employee_client.post(url, body, format="json")
    unknown = employee_client.post(url, unknown_body, format="json")

    assert refused.status_code == unknown.status_code == 404
    assert refused.content == unknown.content
    assert snapshot() == before


def test_a_target_linked_to_several_of_one_owners_applications_is_narrowed_once(
    administrator, administrator_client, administrator_role, employee
):
    """The first link narrows it; the second finds it narrowed, takes access from no one, and so
    links even after the permission is withdrawn."""
    document = make_document(employee, visible_to_roles=BOTH)
    first, second = make_application(administrator), make_application(administrator, employer="Sample Freight Co")
    assert administrator_client.post(documents_url(first.pk), {"document": str(document.pk), "kind": "resume"},
                                     format="json").status_code == 201
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    assert administrator_client.post(documents_url(second.pk), {"document": str(document.pk), "kind": "resume"},
                                     format="json").status_code == 201
    assert Document.objects.get(pk=document.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert ApplicationDocument.objects.filter(document=document).count() == 2


# --- A refused link narrows nothing -----------------------------------------------------------------


def refusal(case, administrator, employee):
    """(application, url, body, expected status) for one refusal, from an Administrator whose
    successful link would narrow a both-roles target. Each case is set up so that only its own
    rule refuses it."""
    application = make_application(administrator)
    document = make_document(employee, title="Synthetic target", visible_to_roles=BOTH)
    meeting = make_meeting(title="Synthetic target call", visible_to_roles=BOTH)
    document_body = {"document": str(document.pk), "kind": "other"}
    if case == "409 too_many_documents":
        for number in range(MAXIMUM_DOCUMENTS_PER_APPLICATION):
            link_document_without_narrowing(application, make_document(employee, title=f"Synthetic {number}",
                                                     visible_to_roles=ADMINISTRATOR_ONLY), APPLICATION_DOCUMENT_OTHER)
        return documents_url(application.pk), document_body, 409
    if case == "400 body":
        return documents_url(application.pk), {"document": str(document.pk), "kind": "nope"}, 400
    if case == "404 someone else's application":
        return documents_url(make_application(employee).pk), document_body, 404
    if case == "404 target outside the scope":
        hidden = make_document(employee, title="Synthetic nobody's", visible_to_roles=[])
        return documents_url(application.pk), {"document": str(hidden.pk), "kind": "other"}, 404
    if case == "409 document_already_linked":
        link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
        return documents_url(application.pk), document_body, 409
    if case == "409 job_ad_already_linked":
        link_document_without_narrowing(application, make_document(employee, title="Synthetic held ad", visible_to_roles=ADMINISTRATOR_ONLY),
                      APPLICATION_DOCUMENT_JOB_AD)
        return documents_url(application.pk), {"document": str(document.pk), "kind": "job_ad"}, 409
    if case == "409 meeting_already_linked":
        link_meeting_without_narrowing(application, meeting)
        return meetings_url(application.pk), {"meeting": str(meeting.pk)}, 409
    if case == "409 too_many_meetings":
        held = Meeting.objects.bulk_create([
            Meeting(title=f"Synthetic held call {number}", meeting_date=datetime.date(2026, 11, 20),
                    transcript_text="SYNTHETIC.", visible_to_roles=ADMINISTRATOR_ONLY)
            for number in range(MAXIMUM_MEETINGS_PER_APPLICATION)
        ])
        ApplicationMeeting.objects.bulk_create([ApplicationMeeting(application=application, meeting=m) for m in held])
        return meetings_url(application.pk), {"meeting": str(meeting.pk)}, 409
    if case == "400 meeting body":
        return meetings_url(application.pk), {"meeting": 7}, 400
    if case == "404 meeting outside the scope":
        hidden = make_meeting(title="Synthetic nobody's call", visible_to_roles=[])
        return meetings_url(application.pk), {"meeting": str(hidden.pk)}, 404
    raise AssertionError(case)


REFUSALS = ["409 too_many_documents", "400 body", "404 someone else's application", "404 target outside the scope",
            "409 document_already_linked", "409 job_ad_already_linked", "409 meeting_already_linked",
            "409 too_many_meetings", "400 meeting body", "404 meeting outside the scope"]


@pytest.mark.parametrize("case", REFUSALS)
def test_a_refused_link_narrows_nothing(administrator, administrator_client, employee, case):
    """The 403's own case is the permission tests' above. snapshot() holds every document's,
    meeting's and chunk's visible_to_roles."""
    url, body, expected = refusal(case, administrator, employee)
    for document in Document.objects.all():
        chunk(DOCUMENT_SOURCE_TYPE, document, 0, "SYNTHETIC.", 0.5)
    for meeting in Meeting.objects.filter(visible_to_roles=BOTH):
        chunk(MEETING_SOURCE_TYPE, meeting, 0, "SYNTHETIC.", 0.5)
    before = snapshot()
    response = administrator_client.post(url, body, format="json")
    assert response.status_code == expected, response.content
    assert snapshot() == before


def test_a_link_that_fails_after_narrowing_rolls_the_narrowing_back(
    administrator, administrator_client, employee, monkeypatch
):
    material = Material(employee)
    application = make_application(administrator)

    def refuse(**kwargs):
        raise RuntimeError("the link could not be written")

    monkeypatch.setattr(ApplicationDocument.objects, "create", refuse)
    before = snapshot()
    with pytest.raises(RuntimeError):
        administrator_client.post(documents_url(application.pk), {"document": str(material.document.pk),
                                                                  "kind": "resume"}, format="json")
    assert snapshot() == before
    assert Document.objects.get(pk=material.document.pk).visible_to_roles == BOTH


# --- Nothing widens it back -----------------------------------------------------------------------


def test_unlinking_leaves_the_narrowing(narrowed, administrator_client):
    application = narrowed.application
    assert administrator_client.delete(document_url(application.pk, narrowed.document.pk)).status_code == 204
    assert administrator_client.delete(meeting_url(application.pk, narrowed.meeting.pk)).status_code == 204
    assert Document.objects.get(pk=narrowed.document.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert Meeting.objects.get(pk=narrowed.meeting.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert narrowed.stamps() == [tuple(ADMINISTRATOR_ONLY)] * 3


def test_deleting_the_application_leaves_the_narrowing(narrowed, administrator_client, employee_client):
    assert administrator_client.delete(detail_url(narrowed.application.pk)).status_code == 204
    assert Document.objects.get(pk=narrowed.document.pk).visible_to_roles == ADMINISTRATOR_ONLY
    assert narrowed.stamps() == [tuple(ADMINISTRATOR_ONLY)] * 3
    assert employee_client.get(f"/api/documents/{narrowed.document.pk}").status_code == 404


# --- The consequences C-15 names ---------------------------------------------------------------------


def test_a_second_owner_of_another_role_hides_it_from_the_first(
    employee, employee_client, administrator, administrator_client
):
    """An Applicant owner links a job ad and a meeting and marks the application Applied; an
    Administrator owner then links the same two, which narrows both to Administrators. The
    Applicant's links become hidden ones (C-14): gone from the detail, their removal the 404, and,
    outside Draft, the job ad's slot still held, which ruling 5 accepts as the one disclosure."""
    ad = make_document(employee, title="Synthetic shared ad", visible_to_roles=BOTH)
    meeting = make_meeting(title="Synthetic shared call", visible_to_roles=BOTH)
    mine = make_application(employee)
    assert employee_client.post(documents_url(mine.pk), {"document": str(ad.pk), "kind": "job_ad"},
                                format="json").status_code == 201
    assert employee_client.post(meetings_url(mine.pk), {"meeting": str(meeting.pk)}, format="json").status_code == 201
    assert employee_client.post(status_url(mine.pk), {"status": APPLICATION_APPLIED}, format="json").status_code == 200

    theirs = make_application(administrator)
    assert administrator_client.post(documents_url(theirs.pk), {"document": str(ad.pk), "kind": "job_ad"},
                                     format="json").status_code == 201
    assert administrator_client.post(meetings_url(theirs.pk), {"meeting": str(meeting.pk)},
                                     format="json").status_code == 201

    body = employee_client.get(detail_url(mine.pk)).json()
    assert (body["documents"], body["meetings"]) == ([], [])
    assert employee_client.delete(document_url(mine.pk, ad.pk)).status_code == 404
    assert employee_client.delete(meeting_url(mine.pk, meeting.pk)).status_code == 404
    replacement = make_document(employee, title="Synthetic replacement ad", visible_to_roles=BOTH)
    refused = employee_client.post(documents_url(mine.pk), {"document": str(replacement.pk), "kind": "job_ad"},
                                   format="json")
    assert refused.status_code == 409
    assert refused.json()["code"] == "job_ad_already_linked"
    assert ApplicationDocument.objects.filter(application=mine, document=ad).exists()
    assert ApplicationMeeting.objects.filter(application=mine, meeting=meeting).exists()


def test_the_owner_still_reads_what_their_link_narrowed(administrator, administrator_client, employee):
    """The Applied rule and the detail read through the owner's scope, which holds the owner's own
    role, so a narrowed job ad still counts and still shows."""
    ad = make_document(employee, title="Synthetic narrowed ad", visible_to_roles=BOTH)
    application = make_application(administrator)
    assert administrator_client.post(documents_url(application.pk), {"document": str(ad.pk), "kind": "job_ad"},
                                     format="json").status_code == 201
    assert Document.objects.get(pk=ad.pk).visible_to_roles == ADMINISTRATOR_ONLY

    response = administrator_client.post(status_url(application.pk), {"status": APPLICATION_APPLIED}, format="json")

    assert response.status_code == 200
    assert [item["document_id"] for item in response.json()["documents"]] == [str(ad.pk)]
