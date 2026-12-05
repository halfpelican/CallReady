"""CR-13 (S2-6): what the API shows of a demo load, from both roles (C-13, C-15; C-12's sync).

``apps/applications/tests/test_demo_data.py`` tests the loader itself. Here, through the routes:

- **The phone's sync** (``GET /api/sync``, S2-5) with the owner's device token returns the loaded
  set: every application with its status, contacts, numbers, linked document kinds and meetings,
  for an owner of either role. The web app's list returns the same applications.
- **Applications are their owner's alone** (C-13): another user, of either role, gets an empty list,
  a 404 for each demo application, and an empty sync.
- **Documents and meetings are the owner's role's only** (C-15), as ``test_c15_owner_only.py``
  probes linked material: when the owner is an Administrator, an Applicant session cannot list,
  open, download, search or ask about any demo document or meeting, and every chunk of them
  carries the Administrator role alone; the Administrator owner still reaches all of it on the
  same surfaces, so a probe that showed nothing to anybody would fail. When the owner is an
  Applicant, the material is narrowed to the Applicant role, which Administrators still read (D-66;
  C-15, "cannot shut out an Administrator").

The answer path runs on a stub service whose question embeds onto a demo chunk's own vector: no
network, no key. Every value is synthetic.
"""

import json

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

import apps.ai
from apps.ai.base import EmbeddingResult, Statement, StatementList
from apps.ai.testing import STUB_EMBEDDING_MODEL
from apps.api.tests.cr01_routes import LIST_URL, detail_url
from apps.api.tests.cr06_routes import SYNC_URL, make_token, token_client
from apps.applications.demo_data import MANIFEST, default_data_directory, load_demo_data
from apps.applications.models import Application
from apps.applications.phone_numbers import normalise_phone_number
from apps.core.constants import ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME, SOURCE_TYPES
from apps.documents.models import ContentChunk, Document
from apps.meetings.models import Meeting
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
APPLICATIONS = json.loads((default_data_directory() / MANIFEST).read_text(encoding="utf-8"))["applications"]
QUESTION = "What does the Digital Health Intern role ask for?"
SEARCH_TERM = "Example"  # in every demo title but the resume's ("Resume: demo-resume"), and in its text


def demo_traces():
    """What a reply about the demo material would carry: each document's and meeting's title and id."""
    return [*(value for document in Document.objects.all() for value in (document.title, str(document.pk))),
            *(value for meeting in Meeting.objects.all() for value in (meeting.title, str(meeting.pk)))]


def disclosed(response) -> list:
    raw = response.content.decode()
    return [trace for trace in demo_traces() if trace in raw]


def stamps() -> set:
    return {tuple(roles) for roles in ContentChunk.objects.values_list("visible_to_roles", flat=True)}


class AimedService:
    """A stub provider whose question embeds onto one demo chunk's own vector, so the answer path
    would admit that chunk to any role that reads it, and whose reply cites the first passage."""

    def __init__(self, vector):
        self.vector = vector

    def embed(self, texts, *, input_type=None):
        return EmbeddingResult(vectors=[list(self.vector)], model=STUB_EMBEDDING_MODEL,
                               dimension=settings.EMBEDDING_DIMENSION)

    def generate_statements(self, question, passages):
        return StatementList(statements=[Statement(text="A grounded statement.", chunk_id=passages[0].chunk_id)])

    def health(self):  # pragma: no cover - the answer path does not ask
        raise AssertionError("not called")


def ask(client, monkeypatch):
    ad = Document.objects.get(title__startswith="Job ad: Digital Health Intern")
    chunk = ContentChunk.objects.filter(source_type=DOCUMENT_SOURCE_TYPE, source_id=ad.pk).order_by("chunk_index").first()
    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: AimedService([float(value) for value in chunk.embedding]))
    response = client.post("/api/ask", {"question": QUESTION}, format="json")
    assert response.status_code == 200
    return response


# --- The phone's sync, from both roles ---------------------------------------------------------------


def test_the_owners_sync_returns_the_loaded_set(session_client):
    owner = session_client.user
    load_demo_data(owner_email=owner.email)
    _, token = make_token(owner)

    response = token_client(token).get(SYNC_URL)

    assert response.status_code == 200, response.content
    synced = {(item["role_title"], item["employer"]): item for item in response.json()}
    assert len(synced) == len(APPLICATIONS)
    for entry in APPLICATIONS:
        item = synced[(entry["roleTitle"], entry["employer"])]
        assert item["status"] == entry["status"]
        assert item["source"] == entry.get("source")
        assert sorted(contact["name"] for contact in item["contacts"]) == sorted(
            contact["name"] for contact in entry.get("contacts", []))
        assert sorted(number["e164"] for contact in item["contacts"] for number in contact["phone_numbers"]) == sorted(
            normalise_phone_number(number["number"]) for contact in entry.get("contacts", [])
            for number in contact.get("phoneNumbers", []))
        snapshot = entry.get("snapshot") or {}
        expected_kinds = sorted(kind for kind, key in (("job_ad", "adFile"), ("resume", "resumeFile")) if key in snapshot)
        assert sorted(document["kind"] for document in item["documents"]) == expected_kinds
        assert len(item["meetings"]) == len(entry.get("callLogs", []))
        assert item["prep_card"] is None
    # The web app's list shows the same applications to the same owner.
    listed = session_client.client.get(LIST_URL)
    assert listed.status_code == 200
    assert len(listed.json()) == len(APPLICATIONS)


# --- Applications are the owner's alone (C-13) ---------------------------------------------------------


@pytest.mark.parametrize("owner_role", ["employee", "administrator"])
def test_no_other_user_of_either_role_sees_the_demo_applications(request, owner_role, api_client):
    users = get_user_model().objects
    owner = request.getfixturevalue(owner_role)
    others = {
        "employee": request.getfixturevalue("employee") if owner_role != "employee" else
        users.create_user("second.employee@example.com", PASSWORD, name="Sam Second"),
        "administrator": request.getfixturevalue("administrator") if owner_role != "administrator" else
        users.create_superuser("second.admin@example.com", PASSWORD, name="Alex Second"),
    }
    load_demo_data(owner_email=owner.email)
    demo_ids = list(Application.objects.filter(owner=owner).values_list("pk", flat=True))
    assert len(demo_ids) == len(APPLICATIONS)

    for role, other in others.items():
        api_client.force_login(other)
        listed = api_client.get(LIST_URL)
        assert (listed.status_code, listed.json()) == (200, []), role
        for application_id in demo_ids:
            assert api_client.get(detail_url(application_id)).status_code == 404, role
        _, token = make_token(other)
        synced = token_client(token).get(SYNC_URL)
        assert (synced.status_code, synced.json()) == (200, []), role
        api_client.logout()


# --- Documents and meetings: the owner's role only (C-15) ------------------------------------------------


def surfaces(client, monkeypatch) -> dict:
    """Every surface probed, mapped to what it disclosed of the demo material: a list of traces for
    the lists, search and the answer, and the ids that were found for the direct reads."""
    found = {
        "documents list": disclosed(client.get("/api/documents")),
        "meetings list": disclosed(client.get("/api/meetings")),
        "keyword search": disclosed(client.get("/api/search", {"q": SEARCH_TERM})),
    }
    opened, downloaded, meetings = [], [], []
    for document in Document.objects.all():
        if client.get(f"/api/documents/{document.pk}").status_code != 404:
            opened.append(document.title)
        response = client.get(f"/api/documents/{document.pk}/download")
        if response.streaming:
            b"".join(response.streaming_content)  # read to the end, closing the stored file
        if response.status_code != 404:
            downloaded.append(document.title)
    for meeting in Meeting.objects.all():
        if client.get(f"/api/meetings/{meeting.pk}").status_code != 404:
            meetings.append(meeting.title)
    found.update({"document detail": opened, "document download": downloaded, "meeting detail": meetings})
    answer = ask(client, monkeypatch)
    found["ask"] = disclosed(answer) + (["answered"] if answer.json()["answered"] else [])
    return found


def test_an_employee_session_gets_nothing_of_an_administrator_owners_demo_material(
    administrator, employee_client, monkeypatch
):
    load_demo_data(owner_email=administrator.email)
    assert Document.objects.exists() and Meeting.objects.exists()
    # Every chunk, of every document and meeting, carries the Administrator role alone.
    assert stamps() == {(ADMINISTRATOR_ROLE_NAME,)}
    assert all(roles == [ADMINISTRATOR_ROLE_NAME] for roles in Document.objects.values_list("visible_to_roles", flat=True))
    assert all(roles == [ADMINISTRATOR_ROLE_NAME] for roles in Meeting.objects.values_list("visible_to_roles", flat=True))

    found = surfaces(employee_client, monkeypatch)

    assert {surface: shown for surface, shown in found.items() if shown} == {}


def test_the_administrator_owner_reaches_their_demo_material_on_the_same_surfaces(
    administrator, administrator_client, monkeypatch
):
    """The mirror, so that a probe that disclosed nothing to anybody would fail."""
    load_demo_data(owner_email=administrator.email)

    found = surfaces(administrator_client, monkeypatch)

    titles = sorted(Document.objects.values_list("title", flat=True))
    assert sorted(found["document detail"]) == sorted(found["document download"]) == titles
    assert sorted(found["meeting detail"]) == sorted(Meeting.objects.values_list("title", flat=True))
    for surface in ("documents list", "meetings list", "keyword search", "ask"):
        assert found[surface], surface
    assert "answered" in found["ask"]


def test_an_employee_owners_demo_material_is_their_roles_and_administrators_still_read_it(
    employee, administrator_client, employee_client
):
    load_demo_data(owner_email=employee.email)
    assert stamps() == {(APPLICANT_ROLE_NAME,)}
    assert all(roles == [APPLICANT_ROLE_NAME] for roles in Document.objects.values_list("visible_to_roles", flat=True))
    assert all(roles == [APPLICANT_ROLE_NAME] for roles in Meeting.objects.values_list("visible_to_roles", flat=True))
    for client in (employee_client, administrator_client):
        for document in Document.objects.all():
            assert client.get(f"/api/documents/{document.pk}").status_code == 200
        for meeting in Meeting.objects.all():
            assert client.get(f"/api/meetings/{meeting.pk}").status_code == 200
        listed = client.get("/api/documents").content.decode()
        assert all(str(document.pk) in listed for document in Document.objects.all())
