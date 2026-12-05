"""FR-15's detail fields on ``GET /api/documents/{id}``: ``extracted_text``, ``tags``, ``can_delete``.

FR-15's detail view shows "its metadata, extracted content, and a download link". D-63 restores
the extracted content D-52 cut, read from ``ExtractedContent`` through the route's scoped lookup
and never reassembled from chunks; D-73 adds the tags by dimension and the server-computed
``can_delete``. The download link is Stage 5 item 2a and is not tested here.

``apps/api/tests/test_document_detail.py`` holds the route's Stage 4 properties (404 out of
scope, no ``file_path`` or ``content_hash``). This file holds what Stage 5 adds. Every
role-dependent test runs from both roles; the 404 test has its Administrator mirror.

Since CallReady's C-19 (S3-0d) ``can_delete`` is the delete route's own check: ``manage_documents``,
or ``delete_own_documents`` on a document the caller uploaded. Who uploaded each test's document
therefore decides it, and each ``can_delete`` test names its uploader; ``second_employee`` is a
second Applicant, for an Applicant looking at another Applicant's upload.
"""

import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings

from apps.accounts.models import Permission, RolePermission
from apps.ai.testing import STUB_EMBEDDING_MODEL
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    DELETE_OWN_DOCUMENTS_PERMISSION,
    DEPARTMENT_DIMENSION,
    DOCUMENT_EXTRACTION_FAILED,
    DOCUMENT_INDEXED,
    MANAGE_DOCUMENTS_PERMISSION,
    PROCESS_DIMENSION,
    PROJECT_DIMENSION,
    SOURCE_TYPES,
    TOPIC_DIMENSION,
)
from apps.documents.models import ContentChunk, ContentTag, Document, ExtractedContent, Tag
from apps.meetings.models import Meeting

pytestmark = pytest.mark.django_db

DOCUMENTS_URL = "/api/documents"
DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
BOTH_ROLES = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]
# FR-15's three (D-63, D-73), and FR-10's three (D-105 and its dated note of 10 November 2026,
# night): the classification object, every tag link with its provenance, and the tags a person may
# apply. apps/api/tests/test_document_classification.py and test_fr10_person_applied_tags.py test
# those.
DETAIL_FIELDS = {"extracted_text", "tags", "can_delete", "classification", "tag_details",
                 "tag_options"}
NO_TAGS = {"project": [], "process": [], "topic": []}

# Two lines and a tab, so a rendering that collapsed or reflowed it would not be equal.
EXTRACTED_TEXT = "Employees may request annual leave in writing.\n\n\tApproval rests with the manager."
CHUNK_TEXT = "A chunk's own text, which overlaps its neighbours and is not the document."


def make_document(uploader, *, title="Leave policy", roles=None, status=DOCUMENT_INDEXED, **fields):
    return Document.objects.create(
        title=title,
        file_type="pdf",
        uploaded_by=uploader,
        status=status,
        visible_to_roles=BOTH_ROLES if roles is None else roles,
        **fields,
    )


def make_chunk(document, text, roles=None):
    return ContentChunk.objects.create(
        source_type=DOCUMENT_SOURCE_TYPE,
        source_id=document.id,
        chunk_index=0,
        chunk_text=text,
        embedding=[0.0] * settings.EMBEDDING_DIMENSION,
        embedding_model=STUB_EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        visible_to_roles=BOTH_ROLES if roles is None else roles,
    )


def tag(source_id, dimension, name, source_type=DOCUMENT_SOURCE_TYPE):
    tag_row, _ = Tag.objects.get_or_create(tag_name=name, dimension=dimension)
    return ContentTag.objects.create(
        tag=tag_row, source_type=source_type, source_id=source_id, applied_by="user", confirmed=True
    )


def detail(client, document):
    response = client.get(f"{DOCUMENTS_URL}/{document.id}")
    assert response.status_code == 200, response.content
    return response


# --- The shape ---------------------------------------------------------------------------------


def test_the_detail_is_the_list_object_plus_exactly_the_detail_fields(session_client):
    document = make_document(session_client.user, department="People")

    [listed] = session_client.client.get(DOCUMENTS_URL).json()
    body = detail(session_client.client, document).json()

    assert set(body) == set(listed) | DETAIL_FIELDS
    assert {key: value for key, value in body.items() if key not in DETAIL_FIELDS} == listed
    # The list stays without them: fifty documents' whole text is not a listing.
    assert not DETAIL_FIELDS & set(listed)


# --- extracted_text (D-63) ---------------------------------------------------------------------


def test_extracted_text_is_the_rows_text_not_the_chunks(session_client):
    """Read from ``ExtractedContent``, never reassembled from chunks: the two differ here."""
    document = make_document(session_client.user)
    ExtractedContent.objects.create(document=document, extracted_text=EXTRACTED_TEXT)
    make_chunk(document, CHUNK_TEXT)

    response = detail(session_client.client, document)

    assert response.json()["extracted_text"] == EXTRACTED_TEXT
    assert CHUNK_TEXT.encode() not in response.content


def test_extracted_text_is_null_when_the_document_has_no_row(session_client):
    """Keyed on the row existing, not on the status: this one says Indexed and has no row."""
    indexed = make_document(session_client.user, title="Indexed, no row")
    failed = make_document(session_client.user, title="Extraction failed",
                           status=DOCUMENT_EXTRACTION_FAILED)

    for document in (indexed, failed):
        body = detail(session_client.client, document).json()
        assert "extracted_text" in body
        assert body["extracted_text"] is None


def test_the_newest_row_is_shown_if_a_document_has_more_than_one(session_client):
    """No shipped path leaves two rows (a reprocess deletes the old one first). If one ever
    did, the detail view shows the newest, the row ``manage.py reindex`` re-embeds from."""
    melbourne = ZoneInfo("Australia/Melbourne")
    document = make_document(session_client.user)
    older = ExtractedContent.objects.create(document=document, extracted_text="Older extraction.")
    newer = ExtractedContent.objects.create(document=document, extracted_text="Newer extraction.")
    # Written oldest first; the timestamps are set, so creation order decides nothing.
    ExtractedContent.objects.filter(pk=newer.pk).update(extracted_at=datetime(2026, 9, 2, tzinfo=melbourne))
    ExtractedContent.objects.filter(pk=older.pk).update(extracted_at=datetime(2026, 9, 1, tzinfo=melbourne))

    assert detail(session_client.client, document).json()["extracted_text"] == "Newer extraction."


def test_an_employee_asking_for_an_administrator_only_document_gets_404_and_no_text(
    employee_client, administrator_client, administrator
):
    """D-63: the extracted text is a document's whole content. It travels only on the scoped
    route, and an Applicant who names an Administrator-only document receives 404 and none of it."""
    secret = "Directors' bonus pool is set at four per cent of profit."
    restricted = make_document(administrator, title="Board remuneration", roles=[ADMINISTRATOR_ROLE_NAME])
    ExtractedContent.objects.create(document=restricted, extracted_text=secret)
    tag(restricted.id, PROJECT_DIMENSION, "succession planning")

    refused = employee_client.get(f"{DOCUMENTS_URL}/{restricted.id}")

    assert refused.status_code == 404
    for trace in (secret, "Board remuneration", "succession planning", "can_delete"):
        assert trace.encode() not in refused.content

    # The mirror: the Administrator, whom the document admits, reads the text.
    body = detail(administrator_client, restricted).json()
    assert body["extracted_text"] == secret
    assert body["tags"]["project"] == ["succession planning"]


# --- tags (D-73) -------------------------------------------------------------------------------


def test_tags_are_listed_by_dimension_sorted_and_only_the_documents_own(session_client):
    user = session_client.user
    document = make_document(user)
    other = make_document(user, title="Another document")
    tag(document.id, PROJECT_DIMENSION, "supplier review")
    tag(document.id, PROJECT_DIMENSION, "budget")
    tag(document.id, PROJECT_DIMENSION, "budget")  # linked twice, listed once
    tag(document.id, TOPIC_DIMENSION, "finance")
    # Department is the column, not a tag (D-72), and is not read from tags here.
    tag(document.id, DEPARTMENT_DIMENSION, "tagged department")
    # Another document's tag, and a meeting tag that happens to share this document's id.
    tag(other.id, PROCESS_DIMENSION, "purchasing")
    tag(document.id, PROCESS_DIMENSION, "meeting process", source_type=MEETING_SOURCE_TYPE)

    response = detail(session_client.client, document)

    body = response.json()
    assert body["tags"] == {"project": ["budget", "supplier review"], "process": [],
                            "topic": ["finance"]}
    # Nothing that is not this document's own link is listed as one of its tags. Since D-105's dated
    # note of 10 November 2026 (night) the body also carries tag_options, the values this document
    # may take, so the check reads the two fields that list the document's own links rather than
    # every byte: "purchasing" is on another document both roles read, and is rightly offered.
    own = json.dumps({key: body[key] for key in ("tags", "tag_details")})
    for trace in ("tagged department", "purchasing", "meeting process"):
        assert trace not in own
    assert "purchasing" in [entry["tag_name"] for entry in body["tag_options"]["Process"]]
    # A Department tag is never an option. "meeting process" is not grown, so it is vocabulary and
    # offered whatever its links (D-105's dated note of 10 November 2026, night: the security
    # review), though it is none of this document's own tags.
    assert b"tagged department" not in response.content
    assert "meeting process" in [entry["tag_name"] for entry in body["tag_options"]["Process"]]


def test_a_document_with_no_tags_has_every_dimension_empty(session_client):
    document = make_document(session_client.user)
    assert detail(session_client.client, document).json()["tags"] == NO_TAGS


# --- can_delete (D-73; since CallReady's C-19, S3-0d, the uploader's delete_own_documents too) -----


def test_can_delete_is_true_for_an_administrator_and_false_for_an_employee(session_client, second_employee):
    """On a document the caller did not upload, ``can_delete`` is ``manage_documents`` alone: true
    for an Administrator, false for an Applicant. Split on 5 December 2026 (C-19, S3-0d): until
    then the document was the caller's own upload, on which an Applicant's ``can_delete`` is now
    true; that half is ``test_can_delete_is_true_on_the_callers_own_upload_from_both_roles``."""
    document = make_document(second_employee)
    expected = session_client.role_name == ADMINISTRATOR_ROLE_NAME
    assert detail(session_client.client, document).json()["can_delete"] is expected


def test_can_delete_is_true_on_the_callers_own_upload_from_both_roles(session_client):
    """C-19: an uploader whose role holds ``delete_own_documents`` may delete their own document, an
    Applicant as well as an Administrator, and the detail says so."""
    document = make_document(session_client.user)
    assert detail(session_client.client, document).json()["can_delete"] is True


def test_can_delete_follows_the_roles_permission_not_the_role_name(
    employee_client, administrator_client, employee_role, administrator_role, second_employee
):
    """D-14: permissions are held against roles. Granting ``manage_documents`` to Applicant and
    revoking it from Administrator moves ``can_delete`` on the next request, both ways. The
    document is a third user's upload, so ``delete_own_documents`` (C-19), which both roles still
    hold, plays no part: until 5 December 2026 it was the Applicant caller's own upload, on which
    ``can_delete`` is now true whatever ``manage_documents`` says."""
    document = make_document(second_employee)
    permission = Permission.objects.get(permission_name=MANAGE_DOCUMENTS_PERMISSION)
    # The premise, before the change: the Applicant may not, the Administrator may.
    assert detail(employee_client, document).json()["can_delete"] is False
    assert detail(administrator_client, document).json()["can_delete"] is True

    RolePermission.objects.create(role=employee_role, permission=permission)
    RolePermission.objects.filter(role=administrator_role, permission=permission).delete()

    assert detail(employee_client, document).json()["can_delete"] is True
    assert detail(administrator_client, document).json()["can_delete"] is False


def revoke(role, *permission_names):
    RolePermission.objects.filter(role=role, permission__permission_name__in=permission_names).delete()


def test_can_delete_is_false_on_another_employees_readable_upload(
    employee_client, second_employee_client, employee, second_employee
):
    """The case the two-role matrix cannot express: each Applicant reads the other's upload, and the
    detail tells neither that they may delete it."""
    for client, uploader in ((employee_client, second_employee), (second_employee_client, employee)):
        assert detail(client, make_document(uploader)).json()["can_delete"] is False


def test_can_delete_is_false_for_an_employee_on_the_administrators_upload(employee_client, administrator):
    assert detail(employee_client, make_document(administrator)).json()["can_delete"] is False


def test_can_delete_is_false_on_ones_own_upload_for_a_role_holding_neither_code(session_client):
    """Ownership without the permission: with ``manage_documents`` and ``delete_own_documents`` both
    taken from the caller's role, the caller's own upload says false, from both roles."""
    revoke(session_client.user.role, MANAGE_DOCUMENTS_PERMISSION, DELETE_OWN_DOCUMENTS_PERMISSION)
    assert detail(session_client.client, make_document(session_client.user)).json()["can_delete"] is False


def test_can_delete_with_only_delete_own_documents_is_true_on_ones_own_upload_alone(
    administrator_client, administrator, administrator_role, employee
):
    """The check reads codes, never a role's name: an Administrator whose role has lost
    ``manage_documents`` but kept ``delete_own_documents`` is told true on its own upload and false
    on an Applicant's, as an Applicant would be."""
    revoke(administrator_role, MANAGE_DOCUMENTS_PERMISSION)
    assert detail(administrator_client, make_document(administrator)).json()["can_delete"] is True
    assert detail(administrator_client, make_document(employee)).json()["can_delete"] is False


def test_an_employees_own_upload_narrowed_away_from_them_has_no_detail_to_say_can_delete(
    employee_client, employee, administrator
):
    """Ownership never gets around the scope (C-19 item 4): the Applicant's own upload, marked for
    Administrators only, is the 404 an unknown id gets, so no ``can_delete`` reaches them."""
    document = make_document(employee, roles=[ADMINISTRATOR_ROLE_NAME])
    refused = employee_client.get(f"{DOCUMENTS_URL}/{document.id}")
    unknown = employee_client.get(f"{DOCUMENTS_URL}/{uuid.uuid4()}")
    assert refused.status_code == unknown.status_code == 404
    assert refused.content == unknown.content
    assert b"can_delete" not in refused.content


def test_a_meeting_has_none_of_the_document_only_detail_fields(session_client):
    """FR-15's detail clause is about documents (D-63's not-covered list): the meeting detail has
    no ``extracted_text`` and no ``tags``. It has carried ``can_delete`` since D-99 added meeting
    deletion; ``apps/api/tests/test_meeting_delete.py`` tests that field."""
    meeting = Meeting.objects.create(
        title="All-hands", meeting_date=datetime(2026, 9, 1).date(),
        transcript_text="Transcript.", visible_to_roles=BOTH_ROLES,
    )
    body = session_client.client.get(f"/api/meetings/{meeting.id}").json()
    assert not (DETAIL_FIELDS - {"can_delete"}) & set(body)
    assert "can_delete" in body
