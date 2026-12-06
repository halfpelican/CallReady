"""CallReady S3-2c (C-13, the S3-2 and S3-5 row): a lone surrogate sent where the platform's error
message repeated the input answers 400, never 500.

DRF's ``ChoiceField`` refuses a value outside its list with ``'"{input}" is not a valid choice.'``.
A JSON string may carry an unpaired surrogate as the escape ``\\ud800``, which ``json`` decodes to a
``str`` holding U+D800. The message then held it, DRF's ``JSONRenderer`` could not encode the reply
as UTF-8 (``UnicodeEncodeError``), and Django answered ``500 {"detail": "A server error occurred."}``
and logged a traceback. S2-2 found and fixed it on CallReady's own choice fields with a message that
repeats nothing (``NOT_A_CHOICE_MESSAGE``); C-13 recorded that the platform's own choice fields had
the same fault. S3-2c's sweep, every writable field of every serializer tried signed out and from
both roles, found seven route-and-field pairs answering 500 in a JSON body, on six field
definitions:

- ``doc_type`` on ``POST /api/documents/{id}/classification``;
- ``dimension`` on ``POST /api/documents/{id}/tags`` (one definition), on both ``proposed-tags``
  routes (one definition, shared) and on ``POST /api/tags`` (one definition);
- an entry of ``visible_to_roles`` on ``POST /api/meetings``;
- ``status`` on ``PATCH /api/knowledge-gaps/{id}``.

**A query parameter or a form field could carry one too.** Django decodes the query string, and a
multipart body's text fields, with the charset the request's ``Content-Type`` names, whatever codec
that is. With ``charset=raw_unicode_escape`` the six ASCII characters ``\\ud800`` decode to U+D800, so
the same fault answered 500 on four more pairs, each its own definition (``status`` and ``sort`` on
``GET /api/documents/browse``, ``focus_type`` on each knowledge-map route), and on two multipart pairs:
the ``visible_to_roles`` form field of ``POST /api/documents`` (its own definition) and of
``POST /api/meetings`` (the definition its JSON body uses). Since S3-2c a server serving
``config.wsgi.application`` refuses any charset but UTF-8 before Django sees the request (``config/wsgi.py``; ``test_nul_in_requests.py``). The Django test client
does not pass through that check, so these tests still reach the fields, and show that the message
holds nothing the client sent even then.

Those are thirteen route-and-field pairs on eleven field definitions (6 + 4 + 1); each definition now
answers ``NOT_A_CHOICE_MESSAGE``, "Not one of the allowed values.", for a lone surrogate and for any
other value outside its list, as the applications routes have since S2-2. ``test_choice_messages_repeat_nothing.py`` fails on a choice field that keeps DRF's own message.

A text field was not among them: DRF's ``CharField`` refuses a lone surrogate with a message that
names its code point (``ProhibitSurrogateCharactersValidator``).

The JSON bodies are sent as raw JSON text holding the escape, as a client would send them.
"""

import json

import pytest
from django.utils import timezone

from apps.api.serializers import NOT_A_CHOICE_MESSAGE
from apps.applications.tests.builders import make_document
from apps.core.constants import ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME
from apps.retrieval.models import KnowledgeGap

pytestmark = pytest.mark.django_db

LONE_SURROGATE = "\ud800"
BOTH = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]
# The refusal of a choice field, and of the first entry of a list of choices, as DRF 3.18 keys a
# list's item errors by the item's place.
REFUSED = [NOT_A_CHOICE_MESSAGE]
FIRST_ENTRY_REFUSED = {"0": [NOT_A_CHOICE_MESSAGE]}


def _send(client, method, url, payload):
    # json.dumps escapes the surrogate as \ud800 (ensure_ascii), the form a client sends.
    return client.generic(method, url, data=json.dumps(payload), content_type="application/json")


def _assert_refused_cleanly(response, field, error_log_file, expected=REFUSED):
    assert response.status_code == 400, response.status_code
    body = json.loads(response.content.decode("utf-8"))  # the reply is UTF-8
    assert body[field] == expected, body
    logged = error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""
    assert "Traceback" not in logged


@pytest.fixture
def document(employee, administrator):
    return make_document(administrator, visible_to_roles=BOTH, department="Synthetic Department")


@pytest.fixture
def gap(db):
    now = timezone.now()
    return KnowledgeGap.objects.create(subject="synthetic gap", occurrence_count=1, first_seen_at=now,
                                       last_seen_at=now)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Not a type"])
def test_the_classification_refuses_a_doc_type_outside_its_list(session_client, document, error_log_file,
                                                                value):
    response = _send(session_client.client, "POST", f"/api/documents/{document.pk}/classification",
                     {"doc_type": value})

    _assert_refused_cleanly(response, "doc_type", error_log_file)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Colour"])  # Department is in this route's list
def test_a_person_applied_tag_refuses_a_dimension_outside_its_list(session_client, document, error_log_file,
                                                                   value):
    response = _send(session_client.client, "POST", f"/api/documents/{document.pk}/tags",
                     {"dimension": value, "tag_name": "synthetic topic"})

    _assert_refused_cleanly(response, "dimension", error_log_file)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Department"])
@pytest.mark.parametrize("action", ["confirm", "reject"])
def test_a_proposed_tag_refuses_a_dimension_outside_its_list(session_client, document, error_log_file,
                                                             action, value):
    response = _send(session_client.client, "POST", f"/api/documents/{document.pk}/proposed-tags/{action}",
                     {"dimension": value, "value": "synthetic value"})

    _assert_refused_cleanly(response, "dimension", error_log_file)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Everyone"])
def test_a_meeting_refuses_a_role_outside_the_list_in_visible_to_roles(session_client, error_log_file, value):
    response = _send(session_client.client, "POST", "/api/meetings",
                     {"title": "Synthetic meeting", "meeting_date": "2026-11-25",
                      "transcript_text": "SYNTHETIC. " * 60, "visible_to_roles": [value]})

    _assert_refused_cleanly(response, "visible_to_roles", error_log_file, FIRST_ENTRY_REFUSED)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Department"])
def test_the_tag_list_refuses_a_dimension_outside_its_list(administrator_client, error_log_file, value):
    response = _send(administrator_client, "POST", "/api/tags", {"dimension": value, "tag_name": "synthetic topic"})

    _assert_refused_cleanly(response, "dimension", error_log_file)


@pytest.mark.parametrize("value", [LONE_SURROGATE, "Closed"])
def test_a_knowledge_gap_refuses_a_status_outside_its_list(administrator_client, gap, error_log_file, value):
    response = _send(administrator_client, "PATCH", f"/api/knowledge-gaps/{gap.pk}", {"status": value})

    _assert_refused_cleanly(response, "status", error_log_file)


def test_an_applicant_is_still_refused_the_administrator_routes_first(employee_client, gap):
    """What must not move: the 403 on the Administrator routes comes before the body is read."""
    assert _send(employee_client, "POST", "/api/tags", {"dimension": LONE_SURROGATE}).status_code == 403
    assert _send(employee_client, "PATCH", f"/api/knowledge-gaps/{gap.pk}",
                 {"status": LONE_SURROGATE}).status_code == 403


# The six ASCII characters \ud800, percent-encoded, which raw_unicode_escape decodes to U+D800.
ESCAPED_SURROGATE = "%5C%75%64%38%30%30"
DECODE_AS_ESCAPES = "text/plain; charset=raw_unicode_escape"
NO_FOCUS_ID = "00000000-0000-0000-0000-000000000000"


@pytest.mark.parametrize("url, field", [
    (f"/api/documents/browse?status={ESCAPED_SURROGATE}", "status"),
    (f"/api/documents/browse?sort={ESCAPED_SURROGATE}", "sort"),
    (f"/api/knowledge-map?focus_type={ESCAPED_SURROGATE}&focus_id={NO_FOCUS_ID}", "focus_type"),
    (f"/api/knowledge-map/evidence?focus_type={ESCAPED_SURROGATE}&focus_id={NO_FOCUS_ID}", "focus_type"),
])
def test_a_query_parameter_choice_refuses_a_lone_surrogate(session_client, error_log_file, url, field):
    # DRF's APIClient.get() would overwrite the Content-Type; generic() sends the one given.
    response = session_client.client.generic("GET", url, data=b"", content_type=DECODE_AS_ESCAPES)

    _assert_refused_cleanly(response, field, error_log_file)


@pytest.mark.parametrize("url, field", [
    ("/api/documents/browse?status=Archived", "status"),
    ("/api/documents/browse?sort=size", "sort"),
    (f"/api/knowledge-map?focus_type=folder&focus_id={NO_FOCUS_ID}", "focus_type"),
    (f"/api/knowledge-map/evidence?focus_type=document&focus_id={NO_FOCUS_ID}", "focus_type"),
])
def test_a_query_parameter_choice_refuses_an_ordinary_value_outside_its_list(session_client, error_log_file,
                                                                             url, field):
    _assert_refused_cleanly(session_client.client.get(url), field, error_log_file)


def _multipart(fields):
    from django.test.client import BOUNDARY, encode_multipart

    return encode_multipart(BOUNDARY, fields), f"multipart/form-data; boundary={BOUNDARY}"


def _sample_upload():
    from django.core.files.uploadedfile import SimpleUploadedFile

    from conftest import FIXTURE_CORPUS

    return SimpleUploadedFile("sample.txt", (FIXTURE_CORPUS / "sample.txt").read_bytes(), "text/plain")


@pytest.mark.parametrize("value, charset", [("\\ud800", "; charset=raw_unicode_escape"), ("Everyone", "")])
def test_a_multipart_meeting_refuses_a_role_outside_the_list(session_client, error_log_file, value, charset):
    body, content_type = _multipart({"title": "Synthetic meeting", "meeting_date": "2026-11-25",
                                     "transcript_text": "SYNTHETIC words. " * 40, "visible_to_roles": value})
    response = session_client.client.generic("POST", "/api/meetings", data=body, content_type=content_type + charset)

    _assert_refused_cleanly(response, "visible_to_roles", error_log_file, FIRST_ENTRY_REFUSED)


@pytest.mark.parametrize("value, charset", [("\\ud800", "; charset=raw_unicode_escape"), ("Everyone", "")])
def test_a_multipart_upload_refuses_a_role_outside_the_list(session_client, error_log_file, value, charset):
    body, content_type = _multipart({"file": _sample_upload(), "title": "Synthetic upload",
                                     "visible_to_roles": value})
    response = session_client.client.generic("POST", "/api/documents", data=body,
                                             content_type=content_type + charset)

    _assert_refused_cleanly(response, "visible_to_roles", error_log_file, FIRST_ENTRY_REFUSED)


def test_a_text_field_keeps_drfs_own_refusal(session_client, error_log_file):
    """What must not move: ``CharField``'s own refusal, which names the code point and was already a
    clean 400, as on ``POST /api/conversations``'s title."""
    response = _send(session_client.client, "POST", "/api/conversations", {"title": LONE_SURROGATE})

    assert response.status_code == 400
    assert response.json() == {"title": ["Surrogate characters are not allowed: U+D800."]}
