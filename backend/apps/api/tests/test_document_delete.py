"""FR-15's deletion: ``DELETE /api/documents/{id}`` (D-73).

FR-15: deletion "is available only to users holding the appropriate permission", "the
requesting user must hold manage_documents to delete", "deleting a document also removes its
extracted content, embeddings and tag links, so that deleted material cannot subsequently be
surfaced through search", and its Responses name 403 without permission and 404 for an unknown
document. D-73 settles the rest: Administrator-only, scoped-first (404 outside scope, then 403),
everything in one transaction, the file removed on commit, 204.

What this file holds FR-15 to is its own promise, tested end to end rather than by row counts
alone: after the delete, a phrase known to be in the document is found by nothing, and a question
only it answered takes no-answer path A without generation being called. The FR-12 record of
what was answered before the delete survives with its chunk null (D-67).

Both roles reach the route: the Administrator's 204 on any document in its scope, the Applicant's
204 on their own upload and 403 on a document someone else uploaded, and the 404 from each.
``apps/documents/tests/test_deletion.py`` tests the deletion function itself: its rollback, its
on-commit file removal and its lock.

**CallReady's C-19 (S3-0d): an uploader may delete their own document.** The route allows a caller
whose role holds ``manage_documents``, or holds ``delete_own_documents`` and uploaded the document
(seeded for both roles by ``applications 0005``), after the scope's 404. The tests below hold it
from both roles and in the case the two-role matrix cannot express, an Applicant acting on another
Applicant's upload (``second_employee``): their own upload deleted with everything derived from it
and its links, the application keeping its status; another Applicant's and the Administrator's
readable uploads refused; their own upload narrowed away from them the unknown id's 404, byte for
byte; the Administrator still deleting anything; and two built roles that show the check reads
permission codes, never a role's name. Every document is made with an explicit uploader, and each
test says whose upload its target is, since that now decides the answer. The check is made twice,
on the looked-up row, which may only refuse, and again under the row's lock, which alone allows
(Benjamin's ruling of 5 December 2026); one test takes a code from the role between the two, and
``test_cr02_link_concurrency.py`` holds the row while a refusal is given.
"""

import datetime
import uuid
from math import sqrt
from pathlib import Path

import pytest
from django.conf import settings
from django.core.files.base import ContentFile

import apps.ai
from apps.accounts.models import RolePermission
from apps.ai.base import EmbeddingResult, Statement, StatementList
from apps.ai.testing import STUB_EMBEDDING_MODEL
from apps.api.tests.cr02_routes import documents_url
from apps.api.tests.cr06_routes import make_token, token_client
from apps.applications.models import Application, ApplicationDocument
from apps.applications.tests.builders import make_application
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    DELETE_OWN_DOCUMENTS_PERMISSION,
    MANAGE_DOCUMENTS_PERMISSION,
    MANAGE_MEETINGS_PERMISSION,
    MANAGE_TAGS_PERMISSION,
    NO_ANSWER_MESSAGE,
    NO_RELEVANT_PASSAGE,
    PROJECT_DIMENSION,
    PROVENANCE_REMOVED_MESSAGE,
    RELEVANCE_THRESHOLD,
    SOURCE_TYPES,
    TOPIC_DIMENSION,
)
from apps.documents.models import ContentChunk, ContentTag, Document, ExtractedContent, Tag
from apps.meetings.models import Meeting
from apps.retrieval.models import AnswerCitation, Conversation, QueryLog
from apps.retrieval.tests.scopes import unreadable_scope

pytestmark = pytest.mark.django_db

DOCUMENTS_URL = "/api/documents"
DOCUMENT_SOURCE_TYPE = SOURCE_TYPES[0]
BOTH_ROLES = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]
FORBIDDEN_BODY = {"detail": f"Your role does not hold the '{MANAGE_DOCUMENTS_PERMISSION}' permission."}

TITLE = "Willow Bridge escalation policy"
# The phrase FR-15's promise is tested with: in the chunk, the extracted text and the file.
PHRASE = "escalation ladder"
PASSAGE = f"Faults on the Willow Bridge follow the {PHRASE}: duty engineer, then the site lead."
QUESTION = "Who is called after the duty engineer on the Willow Bridge?"
STORED_BYTES = PASSAGE.encode()

ABOVE = 0.80
assert RELEVANCE_THRESHOLD < ABOVE


def wide(*components) -> list[float]:
    return list(components) + [0.0] * (settings.EMBEDDING_DIMENSION - len(components))


QUERY = wide(1.0)


def at_cosine(value: float) -> list[float]:
    """A unit vector whose cosine with QUERY is exactly ``value``."""
    return wide(value, sqrt(1.0 - value * value))


class ControlledService:
    """The query vector is QUERY, so a chunk at ``at_cosine(v)`` scores ``v``; the reply cites
    the first passage it was given. The same double ``test_ask.py`` uses, restated."""

    def __init__(self):
        self.embed_calls = []
        self.generate_calls = []

    def embed(self, texts, *, input_type=None):
        self.embed_calls.append(list(texts))
        return EmbeddingResult(
            vectors=[list(QUERY)], model=STUB_EMBEDDING_MODEL, dimension=settings.EMBEDDING_DIMENSION
        )

    def generate_statements(self, question, passages):
        self.generate_calls.append((question, list(passages)))
        return StatementList(
            statements=[Statement(text="The site lead is called next.", chunk_id=passages[0].chunk_id)]
        )

    def health(self):  # pragma: no cover - the answer path does not check provider health
        raise AssertionError("not called")


@pytest.fixture
def service(monkeypatch):
    double = ControlledService()
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: double)
    return double


def tag(document, dimension, name):
    tag_row, _ = Tag.objects.get_or_create(tag_name=name, dimension=dimension)
    return ContentTag.objects.create(
        tag=tag_row, source_type=DOCUMENT_SOURCE_TYPE, source_id=document.id,
        applied_by="user", confirmed=True,
    )


def stored_document(
    uploader, *, title=TITLE, roles=None, text=PASSAGE, department="Operations", cosine=ABOVE,
    chunks=None,
):
    """A document as ingestion leaves it: a stored file, its extracted text, a chunk stamped
    from it (D-17) and, as D-74's seed leaves it, two tag links. ``cosine`` is the chunk's
    score against QUERY, so two documents can be given a rank order.

    ``chunks``, a sequence of ``(text, cosine)``, gives the document several chunks in that
    order instead of the one ``text`` at ``cosine``, as a document longer than CHUNK_SIZE is
    ingested; its extracted text is then theirs joined."""
    roles = BOTH_ROLES if roles is None else roles
    chunks = [(text, cosine)] if chunks is None else list(chunks)
    document = Document.objects.create(
        title=title, file_type="txt", uploaded_by=uploader, department=department,
        visible_to_roles=roles,
    )
    document.file_path.save("escalation.txt", ContentFile(STORED_BYTES), save=True)
    ExtractedContent.objects.create(
        document=document, extracted_text=" ".join(chunk_text for chunk_text, _ in chunks)
    )
    for index, (chunk_text, chunk_cosine) in enumerate(chunks):
        ContentChunk.objects.create(
            source_type=DOCUMENT_SOURCE_TYPE,
            source_id=document.id,
            chunk_index=index,
            chunk_text=chunk_text,
            embedding=at_cosine(chunk_cosine),
            embedding_model=STUB_EMBEDDING_MODEL,
            embedding_dimension=settings.EMBEDDING_DIMENSION,
            visible_to_roles=roles,
        )
    tag(document, PROJECT_DIMENSION, "bridge maintenance")
    tag(document, TOPIC_DIMENSION, "escalation")
    return document


def stored_path(document) -> Path:
    return Path(document.file_path.path)


def remains(document) -> dict:
    """What of ``document`` is still in the database, by table."""
    return {
        "document": Document.objects.filter(pk=document.pk).exists(),
        "extracted_content": ExtractedContent.objects.filter(document_id=document.pk).exists(),
        "chunks": ContentChunk.objects.filter(source_type=DOCUMENT_SOURCE_TYPE, source_id=document.pk).exists(),
        "tag_links": ContentTag.objects.filter(source_type=DOCUMENT_SOURCE_TYPE, source_id=document.pk).exists(),
    }


ALL_PRESENT = {"document": True, "extracted_content": True, "chunks": True, "tag_links": True}
ALL_GONE = {"document": False, "extracted_content": False, "chunks": False, "tag_links": False}


def delete(client, document_id):
    return client.delete(f"{DOCUMENTS_URL}/{document_id}")


# --- 204: the Administrator, and everything derived from the document --------------------------


def test_an_administrator_deletes_a_document_and_everything_derived_from_it(
    administrator_client, employee, django_capture_on_commit_callbacks
):
    document = stored_document(employee)
    survivor = stored_document(employee, title="Unrelated survivor")
    path = stored_path(document)
    assert remains(document) == ALL_PRESENT and path.exists()  # the premise

    with django_capture_on_commit_callbacks(execute=True):
        response = delete(administrator_client, document.id)

    assert response.status_code == 204
    assert response.content == b""
    assert remains(document) == ALL_GONE
    assert not path.exists()
    # Nothing of any other document moved, and the tag vocabulary stays (D-73).
    assert remains(survivor) == ALL_PRESENT
    assert stored_path(survivor).exists()
    assert set(Tag.objects.values_list("tag_name", flat=True)) == {"bridge maintenance", "escalation"}


def test_the_stored_file_is_removed_only_when_the_delete_commits(
    administrator_client, employee, django_capture_on_commit_callbacks
):
    document = stored_document(employee)
    path = stored_path(document)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        assert delete(administrator_client, document.id).status_code == 204
        # The rows are gone inside the transaction; the file waits for the commit.
        assert remains(document) == ALL_GONE
        assert path.exists()

    assert len(callbacks) == 1
    assert not path.exists()


def test_an_administrator_can_delete_a_document_visible_only_to_employees(
    administrator_client, employee, django_capture_on_commit_callbacks
):
    """D-66 puts every Applicant-only document in an Administrator's scope, so none is
    undeletable (D-73)."""
    document = stored_document(employee, roles=[APPLICANT_ROLE_NAME])

    with django_capture_on_commit_callbacks(execute=True):
        assert delete(administrator_client, document.id).status_code == 204

    assert remains(document) == ALL_GONE


# --- 403: in scope, without manage_documents ---------------------------------------------------


def test_an_employee_gets_403_on_a_document_in_scope_and_nothing_is_deleted(
    employee_client, employee, second_employee, django_capture_on_commit_callbacks
):
    """The base role lacks ``manage_documents``, so it is refused on a document it may see but did
    not upload. Split on 5 December 2026 (C-19, S3-0d): until then the target was the caller's own
    upload, which an Applicant may now delete. The refusal of a caller without the right is kept
    here, on another Applicant's upload; the caller's own upload, deleted, is
    ``test_an_employee_deletes_their_own_upload_and_everything_derived_from_it`` below; and a role
    without either code refused on its own upload is
    ``test_a_role_holding_neither_code_is_refused_on_its_own_upload``."""
    document = stored_document(second_employee)
    # The premise: the Applicant may see it, so the 403 is about the permission and nothing else.
    assert employee_client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 200

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(employee_client, document.id)

    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert callbacks == []
    assert remains(document) == ALL_PRESENT
    assert stored_path(document).read_bytes() == STORED_BYTES


def test_an_administrator_without_the_permission_gets_403(
    administrator_client, administrator_role, employee
):
    """The permission is the role's (D-14), not the role name's: revoked from Administrator,
    it refuses an Administrator. The document is an Applicant's upload, so the
    ``delete_own_documents`` the Administrator still holds (C-19) does not apply to it."""
    RolePermission.objects.filter(
        role=administrator_role, permission__permission_name=MANAGE_DOCUMENTS_PERMISSION
    ).delete()
    document = stored_document(employee)

    response = delete(administrator_client, document.id)

    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert remains(document) == ALL_PRESENT


# --- C-19: an uploader deletes their own document (S3-0d) ------------------------------------


def revoke(role, *permission_names):
    """Take codes from a role, as the platform's own permission tests build a role without one
    (test_rbac.py, test_document_upload.py): the seed gives no role these combinations."""
    RolePermission.objects.filter(role=role, permission__permission_name__in=permission_names).delete()


def found_by_search_and_ask(client) -> tuple[list, bool]:
    """What ``client`` gets for PHRASE from the keyword search and for QUESTION from the answer path:
    the document ids found, and whether the question was answered."""
    found = client.get("/api/search", {"q": PHRASE})
    assert found.status_code == 200
    asked = client.post("/api/ask", {"question": QUESTION}, format="json")
    assert asked.status_code == 200
    return [item["source_id"] for item in found.json()["documents"]["results"]], asked.json()["answered"]


def test_an_employee_deletes_their_own_upload_and_everything_derived_from_it(
    employee_client, administrator_client, employee, service, django_capture_on_commit_callbacks
):
    """C-19 items 1 to 3 and 12. The Applicant uploaded the document, linked it through the route as
    the job ad of their own application and marked that application Applied. Their delete is the
    204: the document, its extracted text, its chunks, its tag links and its link go in one
    transaction, the stored file when it commits, and the application keeps its status (C-14 ruling
    3). Afterwards neither role finds it by search, and a question only it answered takes no-answer
    path A, with generation not called again."""
    document = stored_document(employee)
    # Another of the Applicant's uploads, which the delete must leave: no PHRASE in it, and scored
    # below the threshold, so it never answers QUESTION.
    survivor = stored_document(employee, title="Unrelated survivor", text="Tram timetables for March.",
                               cosine=BELOW)
    application = make_application(employee)
    linked = employee_client.post(documents_url(application.pk),
                                  {"document": str(document.pk), "kind": APPLICATION_DOCUMENT_JOB_AD},
                                  format="json")
    assert linked.status_code == 201, linked.content
    application.change_status(APPLICATION_APPLIED, changed_by=employee)
    path = stored_path(document)
    # The premises: everything is there; the caller holds delete_own_documents and not
    # manage_documents; and both roles find the document and have the question answered.
    assert remains(document) == ALL_PRESENT and path.exists()
    assert ApplicationDocument.objects.filter(document=document).exists()
    codes = set(employee.role.permissions.values_list("permission_name", flat=True))
    assert DELETE_OWN_DOCUMENTS_PERMISSION in codes and MANAGE_DOCUMENTS_PERMISSION not in codes
    for client in (employee_client, administrator_client):
        assert found_by_search_and_ask(client) == ([str(document.id)], True)
    generated_before = len(service.generate_calls)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(employee_client, document.id)
        assert path.exists()  # the file waits for the commit

    assert response.status_code == 204
    assert response.content == b""
    assert len(callbacks) == 1
    assert remains(document) == ALL_GONE
    assert not path.exists()
    assert not ApplicationDocument.objects.filter(document_id=document.id).exists()
    assert Application.objects.get(pk=application.pk).status == APPLICATION_APPLIED
    assert employee_client.get(f"/api/applications/{application.pk}").json()["documents"] == []
    assert remains(survivor) == ALL_PRESENT and stored_path(survivor).exists()
    for client in (employee_client, administrator_client):
        logged_before = set(QueryLog.objects.values_list("id", flat=True))
        assert found_by_search_and_ask(client) == ([], False)
        assert QueryLog.objects.exclude(id__in=logged_before).get().no_answer_reason == NO_RELEVANT_PASSAGE
        assert client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 404
    assert len(service.generate_calls) == generated_before


def test_an_employee_gets_403_on_another_employees_readable_upload_and_nothing_changes(
    employee_client, second_employee_client, employee, second_employee, django_capture_on_commit_callbacks
):
    """The case the two-role matrix cannot express (C-19, "The build's conditions"): an Applicant
    acting on another Applicant's upload. Each reads the other's, and neither may delete it:
    ``delete_own_documents`` is about the uploader, never the role."""
    for caller, client, uploader in ((employee, employee_client, second_employee),
                                     (second_employee, second_employee_client, employee)):
        document = stored_document(uploader, title=f"Uploaded by {uploader.email}")
        assert client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 200  # the premise

        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            response = delete(client, document.id)

        assert response.status_code == 403, caller.email
        assert response.json() == FORBIDDEN_BODY
        assert callbacks == []
        assert remains(document) == ALL_PRESENT
        assert stored_path(document).read_bytes() == STORED_BYTES


def test_an_employee_gets_403_on_the_administrators_readable_upload(
    employee_client, administrator, django_capture_on_commit_callbacks
):
    """C-19 item 6: an Applicant cannot delete a document the Administrator account uploaded, though
    they read it."""
    document = stored_document(administrator)
    assert employee_client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 200  # the premise

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(employee_client, document.id)

    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert callbacks == []
    assert remains(document) == ALL_PRESENT


def test_an_employees_own_upload_narrowed_away_from_them_is_the_unknown_ids_404(
    employee_client, administrator_client, employee, administrator, django_capture_on_commit_callbacks
):
    """C-19 item 4 and invariant 1: ownership never gets around the scope. The Applicant uploaded the
    document; the Administrator account then linked it to its own application, which narrows it to
    Administrators (C-15). To its uploader it is now exactly an id that names nothing: the same 404
    and the same bytes, from the detail and from the delete, and nothing is deleted."""
    document = stored_document(employee)
    linked = administrator_client.post(documents_url(make_application(administrator).pk),
                                       {"document": str(document.pk), "kind": "other"}, format="json")
    assert linked.status_code == 201, linked.content
    assert Document.objects.get(pk=document.pk).visible_to_roles == [ADMINISTRATOR_ROLE_NAME]  # the premise
    unknown = uuid.uuid4()

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        refused = delete(employee_client, document.id)
    nothing = delete(employee_client, unknown)

    assert refused.status_code == nothing.status_code == 404
    assert refused.content == nothing.content
    assert refused.json() == {"detail": "No Document matches the given query."}
    assert employee_client.get(f"{DOCUMENTS_URL}/{document.id}").content == (
        employee_client.get(f"{DOCUMENTS_URL}/{unknown}").content
    )
    assert callbacks == []
    assert remains(document) == ALL_PRESENT
    assert stored_path(document).exists()


@pytest.mark.parametrize("uploader_fixture", ["employee", "second_employee", "administrator"])
def test_an_administrator_still_deletes_any_document(
    request, administrator_client, uploader_fixture, django_capture_on_commit_callbacks
):
    """C-19 changes nothing for ``manage_documents``: the Administrator deletes an Applicant's
    upload, another Applicant's, and its own."""
    document = stored_document(request.getfixturevalue(uploader_fixture))

    with django_capture_on_commit_callbacks(execute=True):
        response = delete(administrator_client, document.id)

    assert response.status_code == 204
    assert remains(document) == ALL_GONE
    assert not stored_path(document).exists()


def test_a_role_holding_neither_code_is_refused_on_its_own_upload(
    session_client, django_capture_on_commit_callbacks
):
    """Ownership without the permission deletes nothing (C-19, "The build's conditions"). From both
    roles: with ``manage_documents`` and ``delete_own_documents`` both taken from the caller's role,
    the caller's own upload is refused with the same 403, and nothing is deleted."""
    revoke(session_client.user.role, MANAGE_DOCUMENTS_PERMISSION, DELETE_OWN_DOCUMENTS_PERMISSION)
    document = stored_document(session_client.user)
    assert session_client.client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 200  # the premise

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(session_client.client, document.id)

    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert callbacks == []
    assert remains(document) == ALL_PRESENT


def test_an_administrator_with_only_delete_own_documents_deletes_only_its_own_uploads(
    administrator_client, administrator, administrator_role, employee, django_capture_on_commit_callbacks
):
    """The check reads permission codes, never a role's name: an Administrator whose role has lost
    ``manage_documents`` but kept ``delete_own_documents`` is treated exactly as an Applicant is. Its
    own upload is the 204; an Applicant's upload, which it reads, is the 403."""
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    own = stored_document(administrator, title="The Administrator's own upload")
    theirs = stored_document(employee, title="An Applicant's upload")

    refused = delete(administrator_client, theirs.id)
    with django_capture_on_commit_callbacks(execute=True):
        allowed = delete(administrator_client, own.id)

    assert refused.status_code == 403
    assert refused.json() == FORBIDDEN_BODY
    assert remains(theirs) == ALL_PRESENT
    assert allowed.status_code == 204
    assert remains(own) == ALL_GONE


def test_a_code_taken_from_the_role_between_the_two_checks_is_refused_under_the_lock(
    employee, employee_client, monkeypatch, django_capture_on_commit_callbacks
):
    """The check is made twice (Benjamin's ruling on C-19's design item 5, 5 December 2026): on the
    looked-up row, which may only refuse, and on the row read again under its lock, which alone
    allows. ``uploaded_by`` does not change, and the role is the one read when the request was
    authenticated, so the second check can answer otherwise than the first only if the role's
    ``role_permissions`` changed in between. No route writes them; a migration (``migrate
    applications 0004`` reverses ``delete_own_documents``'s seed) or a shell can.

    Here ``delete_own_documents`` is taken from the Applicant's role as the route takes the row's
    lock, inside the request's transaction, standing in for a change committed by another between
    the two checks. The first check allowed the uploader, since the lock was reached; the second
    refuses with the same 403, and nothing is deleted."""
    import apps.api.views as views

    document = stored_document(employee)
    real_lock = views.lock_document_or_404
    locked = []

    def lock_then_take_the_code(request, document_to_lock, **kwargs):
        row = real_lock(request, document_to_lock, **kwargs)
        locked.append(row.pk)
        revoke(employee.role, DELETE_OWN_DOCUMENTS_PERMISSION)
        return row

    monkeypatch.setattr(views, "lock_document_or_404", lock_then_take_the_code)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(employee_client, document.id)

    assert locked == [document.pk]  # the first check allowed: the route went on to the lock
    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert callbacks == []
    assert remains(document) == ALL_PRESENT
    assert stored_path(document).read_bytes() == STORED_BYTES


def test_the_delete_refuses_a_device_token_from_the_uploader(employee, django_capture_on_commit_callbacks):
    """C-19 changes nothing for C-02's device tokens: the delete route takes a session and no token,
    so the Applicant's own phone token is the 401 on the Applicant's own upload, naming the session's
    scheme, and nothing is deleted."""
    document = stored_document(employee)
    _, token = make_token(employee)

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        response = delete(token_client(token), document.id)

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Session"
    assert callbacks == []
    assert remains(document) == ALL_PRESENT


# --- C-19: delete_own_documents confers nothing else (design items 7, 10 and 11) ----------------


VOCABULARY_ROUTES = (
    ("get", "/api/tags"), ("post", "/api/tags"), ("delete", "/api/tags/{id}"),
    ("get", "/api/departments"), ("post", "/api/departments"), ("delete", "/api/departments/{id}"),
)


def test_the_vocabulary_routes_still_refuse_an_employee(employee, employee_client):
    """C-19 item 10: the shared vocabulary stays the Administrator's, under ``manage_tags``. The
    Applicant, who now holds ``delete_own_documents``, is still refused on every route of it, with
    ``manage_tags``'s 403, before any lookup or body."""
    assert DELETE_OWN_DOCUMENTS_PERMISSION in set(employee.role.permissions.values_list("permission_name", flat=True))
    for method, path in VOCABULARY_ROUTES:
        response = getattr(employee_client, method)(path.format(id=uuid.uuid4()), {}, format="json")
        assert response.status_code == 403, (method, path)
        assert response.json() == {"detail": f"Your role does not hold the '{MANAGE_TAGS_PERMISSION}' permission."}


def test_an_employee_still_cannot_delete_a_meeting(employee_client):
    """C-19 item 11: meeting deletion is unchanged, ``manage_meetings`` alone, whatever the Applicant
    holds for documents. A meeting in their scope is the 403 and stays."""
    meeting = Meeting.objects.create(
        title="Synthetic call both roles read", meeting_date=datetime.date(2026, 11, 25),
        transcript_text="Synthetic notes.", visible_to_roles=BOTH_ROLES,
    )
    assert employee_client.get(f"/api/meetings/{meeting.id}").json()["can_delete"] is False

    response = employee_client.delete(f"/api/meetings/{meeting.id}")

    assert response.status_code == 403
    assert response.json() == {"detail": f"Your role does not hold the '{MANAGE_MEETINGS_PERMISSION}' permission."}
    assert Meeting.objects.filter(pk=meeting.pk).exists()


def test_delete_own_documents_does_not_pass_the_narrowing_check_even_on_ones_own_upload(
    administrator, administrator_client, administrator_role
):
    """C-19 item 7: a link whose narrowing takes read access from another role still needs
    ``manage_documents`` (C-15). An Administrator whose role has lost it but kept
    ``delete_own_documents`` links its own upload, visible to both roles, to its own application:
    owner, uploader and holder of the uploader's code, it is refused with the link route's 403, and
    nothing is narrowed or linked."""
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    assert DELETE_OWN_DOCUMENTS_PERMISSION in set(administrator_role.permissions.values_list("permission_name", flat=True))
    document = stored_document(administrator)
    application = make_application(administrator)

    response = administrator_client.post(documents_url(application.pk),
                                         {"document": str(document.pk), "kind": "resume"}, format="json")

    assert response.status_code == 403
    assert response.json() == FORBIDDEN_BODY
    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH_ROLES
    assert list(ContentChunk.objects.filter(source_id=document.pk).values_list("visible_to_roles", flat=True)) == [
        BOTH_ROLES]
    assert not ApplicationDocument.objects.filter(document=document).exists()


# --- 404 before 403: scope first ---------------------------------------------------------------


def test_unknown_and_out_of_scope_are_both_404_and_never_403(session_client, administrator):
    """D-73's order, from both roles. For the Applicant the document is Administrator-only and the
    role lacks ``manage_documents`` too, so a check in the other order would answer 403 and
    confirm the document exists. For the Administrator it is stamped ``[]`` (D-66)."""
    restricted = stored_document(administrator, title="Board remuneration",
                                 roles=unreadable_scope(session_client.role_name))

    out_of_scope = delete(session_client.client, restricted.id)
    unknown = delete(session_client.client, uuid.uuid4())

    assert out_of_scope.status_code == unknown.status_code == 404
    assert out_of_scope.content == unknown.content
    assert b"Board remuneration" not in out_of_scope.content
    assert remains(restricted) == ALL_PRESENT
    assert stored_path(restricted).exists()


def test_an_anonymous_delete_is_401_and_deletes_nothing(api_client, employee):
    document = stored_document(employee)
    assert delete(api_client, document.id).status_code == 401
    assert remains(document) == ALL_PRESENT


# --- What FR-15 promises: deleted material is not surfaced again --------------------------------


def test_a_deleted_document_is_gone_from_the_list_browse_and_detail(
    administrator_client, employee_client, employee
):
    document = stored_document(employee)
    stored_document(employee, title="Unrelated survivor", department="Finance")

    assert delete(administrator_client, document.id).status_code == 204

    for client in (employee_client, administrator_client):
        listed = client.get(DOCUMENTS_URL).json()
        assert [item["title"] for item in listed] == ["Unrelated survivor"]
        body = client.get(f"{DOCUMENTS_URL}/browse").json()
        assert [item["title"] for item in body["documents"]] == ["Unrelated survivor"]
        # Its department and its tags' counts went with it: one document left, counted once.
        assert body["facets"]["department"] == [{"value": "Finance", "count": 1}]
        assert body["facets"]["project"] == [{"value": "bridge maintenance", "count": 1}]
        assert client.get(f"{DOCUMENTS_URL}/{document.id}").status_code == 404
        # A second delete of the same id is the unknown-document 404.
        assert delete(client, document.id).status_code == 404


def test_after_a_delete_search_finds_nothing_and_a_question_only_it_answered_takes_path_a(
    employee_client, administrator_client, employee, administrator, service
):
    """FR-15: "so that deleted material cannot subsequently be surfaced through search". Before
    the delete both roles find the phrase and have the question answered; after it, both find
    nothing and the question takes no-answer path A, with generation never called."""
    document = stored_document(employee)
    users = {employee_client: employee, administrator_client: administrator}

    for client in users:
        found = client.get("/api/search", {"q": PHRASE}).json()
        assert [item["source_id"] for item in found["documents"]["results"]] == [str(document.id)]
        assert client.post("/api/ask", {"question": QUESTION}, format="json").json()["answered"] is True
    generated_before = len(service.generate_calls)
    assert generated_before == 2  # the premise: the question was answered from this document

    assert delete(administrator_client, document.id).status_code == 204

    for client, user in users.items():
        searched = client.get("/api/search", {"q": PHRASE})
        assert searched.status_code == 200
        assert searched.json()["total_count"] == 0
        assert searched.json()["documents"] == {"count": 0, "results": []}
        # The reply echoes the term searched for; nothing of the document is beside it.
        for trace in (TITLE, str(document.id), "duty engineer"):
            assert trace.encode() not in searched.content

        logged_before = set(QueryLog.objects.values_list("id", flat=True))
        asked = client.post("/api/ask", {"question": QUESTION}, format="json")
        assert asked.status_code == 200
        body = asked.json()
        assert body["answered"] is False
        assert body["message"] == NO_ANSWER_MESSAGE
        assert body["statements"] == [] and body["sources"] == [] and body["partial_matches"] == []
        row = QueryLog.objects.exclude(id__in=logged_before).get()
        assert row.user == user
        assert row.answered is False
        assert row.no_answer_reason == NO_RELEVANT_PASSAGE  # path A, not B

    # Path A returns without invoking generation at all (invariant 7).
    assert len(service.generate_calls) == generated_before


# A document of three chunks whose answer is in the MIDDLE one: the other two score below the
# threshold, so the question's only answer is chunk 1, never chunk 0.
OPENING = "Willow Bridge fault handling, part one: who this procedure applies to."
CLOSING = "Willow Bridge fault handling, part three: how each call is recorded afterwards."
BELOW = 0.10
assert BELOW < RELEVANCE_THRESHOLD


def test_after_a_delete_a_question_answered_from_a_later_chunk_takes_path_a_and_no_chunk_remains(
    employee_client, administrator_client, employee, administrator, service
):
    """Item 9a: "after a delete, a question whose only answer lived in that document returns
    no-answer, and none of its chunks remain", for a document of more than one chunk.

    Every other delete test's document has exactly one chunk, so "none of its chunks remain"
    could not be told from "its first chunk is gone": a delete that removed only ``chunk_index``
    0 passed all of them. A chunk left behind is still stamped and still retrievable, and failing
    closed on the deleted source row drops it from ``sources`` only, not from what generation is
    sent (``test_source_rows_fail_closed.py``), so the deleted document would go on answering.
    """
    document = stored_document(
        employee, chunks=[(OPENING, BELOW), (PASSAGE, ABOVE), (CLOSING, BELOW)]
    )
    chunks = ContentChunk.objects.filter(source_type=DOCUMENT_SOURCE_TYPE, source_id=document.id)
    answer_chunk = chunks.get(chunk_index=1)
    assert chunks.count() == 3  # the premise
    users = {employee_client: employee, administrator_client: administrator}

    for client in users:
        live = client.post("/api/ask", {"question": QUESTION}, format="json").json()
        # The premise: answered, and from the middle chunk.
        assert live["answered"] is True
        assert [statement["chunk_id"] for statement in live["statements"]] == [str(answer_chunk.id)]
    generated_before = len(service.generate_calls)
    assert generated_before == 2

    assert delete(administrator_client, document.id).status_code == 204

    for client, user in users.items():
        logged_before = set(QueryLog.objects.values_list("id", flat=True))
        asked = client.post("/api/ask", {"question": QUESTION}, format="json")
        assert asked.status_code == 200
        body = asked.json()
        assert body["answered"] is False
        assert body["message"] == NO_ANSWER_MESSAGE
        assert body["statements"] == [] and body["sources"] == [] and body["partial_matches"] == []
        for trace in (PASSAGE, str(answer_chunk.id)):
            assert trace.encode() not in asked.content
        row = QueryLog.objects.exclude(id__in=logged_before).get()
        assert row.user == user
        assert row.no_answer_reason == NO_RELEVANT_PASSAGE  # path A, not B

    assert len(service.generate_calls) == generated_before
    # None of the three, not only the first.
    assert not ContentChunk.objects.filter(
        source_type=DOCUMENT_SOURCE_TYPE, source_id=document.id
    ).exists()


def test_a_citation_of_a_deleted_chunk_survives_with_its_chunk_null(
    employee_client, administrator_client, employee, service
):
    """D-67: the FR-12 record of what was answered outlives the delete, by identifier and
    without text, and a reopened turn renders it as provenance removed."""
    document = stored_document(employee)
    chunk = ContentChunk.objects.get(source_type=DOCUMENT_SOURCE_TYPE, source_id=document.id)
    conversation = Conversation.objects.create(user=employee, title="Bridge faults")
    answered = employee_client.post(
        "/api/ask", {"question": QUESTION, "conversation_id": str(conversation.id)}, format="json"
    )
    assert answered.json()["answered"] is True
    citation = AnswerCitation.objects.get(query__conversation=conversation)
    assert citation.chunk_id == chunk.id  # the premise

    assert delete(administrator_client, document.id).status_code == 204

    citation.refresh_from_db()
    assert citation.chunk_id is None
    assert citation.chunk_uuid == chunk.id
    assert QueryLog.objects.get(pk=citation.query_id).retrieved_chunk_ids == [chunk.id]

    reopened = employee_client.get(f"/api/conversations/{conversation.id}")
    [turn] = reopened.json()["turns"]
    assert turn["statements"] == []
    assert turn["sources"] == []  # no passage outlives the delete, in the panel either (D-78)
    assert turn["provenance_removed"] is True
    assert turn["message"] == PROVENANCE_REMOVED_MESSAGE
    assert PHRASE.encode() not in reopened.content
    assert TITLE.encode() not in reopened.content


CONSULTED_TITLE = "Willow Bridge inspection calendar"
CONSULTED_PASSAGE = "The Willow Bridge bearings are inspected every April by the structures team."


def test_a_consulted_but_uncited_document_deleted_is_gone_from_the_reopened_panel(
    session_client, administrator_client, employee, service, django_capture_on_commit_callbacks
):
    """D-78 item 4 through FR-15's real deletion (D-73), read from an Applicant session and an
    Administrator session.

    The reader's turn cited one document and consulted a second it did not cite. An
    Administrator deletes the second through ``DELETE /api/documents/{id}``. The reopened turn is
    still answered, its statement is unchanged, and its panel lists the cited document alone:
    the deleted one's title, identifiers and passage are nowhere in the body. FR-15's "deleted
    material cannot subsequently be surfaced" holds on the reopen path because the passage is
    read from the chunk and no copy of it was ever stored (D-67).
    """
    cited = stored_document(employee, cosine=0.90)
    consulted = stored_document(
        employee, title=CONSULTED_TITLE, text=CONSULTED_PASSAGE, department="Structures",
        cosine=0.80,
    )
    consulted_chunk = ContentChunk.objects.get(
        source_type=DOCUMENT_SOURCE_TYPE, source_id=consulted.id
    )
    conversation = Conversation.objects.create(user=session_client.user, title="Bridge faults")
    live = session_client.client.post(
        "/api/ask", {"question": QUESTION, "conversation_id": str(conversation.id)}, format="json"
    ).json()
    # The premise: both documents consulted, in rank order, and only the first cited.
    assert [source["title"] for source in live["sources"]] == [TITLE, CONSULTED_TITLE]
    assert str(consulted_chunk.id) not in {statement["chunk_id"] for statement in live["statements"]}
    [before] = session_client.client.get(f"/api/conversations/{conversation.id}").json()["turns"]
    assert before["sources"] == live["sources"]

    with django_capture_on_commit_callbacks(execute=True):
        assert delete(administrator_client, consulted.id).status_code == 204

    reopened = session_client.client.get(f"/api/conversations/{conversation.id}")

    assert reopened.status_code == 200
    [turn] = reopened.json()["turns"]
    assert turn["answered"] is True
    assert turn["statements"] == before["statements"]
    assert turn["sources"] == [before["sources"][0]]
    assert turn["sources"][0]["source_id"] == str(cited.id)
    for trace in (CONSULTED_TITLE, CONSULTED_PASSAGE, str(consulted.id), str(consulted_chunk.id)):
        assert trace.encode() not in reopened.content, trace
