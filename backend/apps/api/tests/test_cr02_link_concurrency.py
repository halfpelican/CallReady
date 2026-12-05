"""A link insert racing the platform's delete of the same document or meeting (CR-02, S2-3).

The link POST locks the document's or meeting's row, through the caller's scope, before it decides
anything about it (apps/api/application_views.py, "Locks"); ``delete_document`` and
``delete_meeting`` lock the same row first (D-73's clarification of 7 October 2026, D-99). So
whichever takes the row first goes first:

- **The delete first.** The link POST waits for the row, the delete commits, and the row, read
  again, is gone: the link POST answers the one 404 and writes nothing.
- **The link first.** The delete waits for the row, the link commits, and the delete then removes
  the new link with the document or meeting (Benjamin's ruling 3).

Each order runs twice since S2-3b (C-15): linked by an Applicant owner, which leaves the source as
it is, and by an Administrator owner, whose link narrows it to Administrators and re-stamps its
chunk under the same row lock. Either way the race ends with no source, no chunk and no link.

**What it catches.** Without the row lock, in the first order the link POST reads the row the
delete has not yet committed away, inserts its link and commits; the link's foreign key, which
Django declares ``DEFERRABLE INITIALLY DEFERRED``, is checked at that commit, waits for the delete,
and then fails: an ``IntegrityError``, a 500. The test asserts the 404. Measured on 1 December
2026 for documents by removing ``select_for_update()`` from the document link: the first test below
then failed with ``ForeignKeyViolation`` on ``application_documents``, raised at commit. The
meeting case was not measured that way; it takes the same lock in the same place.

**Deterministic, not timed**, as ``apps/applications/tests/test_status_event_concurrency.py`` is.
The first request runs in a thread and is held at a point where it holds the row: the delete just
after its lock, when it reaches the chunks; the link just after its insert, when it builds the
reply. The second starts in another thread, and the test waits until Postgres reports a
connection waiting on a lock before letting the first go on. Every wait has a timeout.

**``transaction=True``**: each thread has its own connection, which cannot see a test transaction's
uncommitted rows, so this test commits for real, and ``serialized_rollback`` restores the rows the
migrations seeded.
"""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.db import connection, connections
from rest_framework.test import APIClient

import apps.api.application_views as application_views
import apps.documents.deletion as document_deletion
import apps.meetings.deletion as meeting_deletion
from apps.api.tests.cr02_routes import documents_url, meetings_url
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import make_application, make_document, make_meeting
from apps.documents.models import ContentChunk, Document
from apps.meetings.models import Meeting

pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)

PATIENCE = 30
FIRST, SECOND = "first request", "second request"


class Request(threading.Thread):
    """One request from a signed-in client, in a thread of its own and so on its own database
    connection, closed when it ends. Its response, or what it raised, is kept for the test."""

    def __init__(self, name, client, method, url, body=None):
        super().__init__(name=name, daemon=True)
        self.client, self.method, self.url, self.body = client, method, url, body
        self.response = None
        self.error: BaseException | None = None

    def run(self):
        try:
            if self.body is None:
                self.response = getattr(self.client, self.method)(self.url)
            else:
                self.response = getattr(self.client, self.method)(self.url, self.body, format="json")
        except BaseException as error:  # re-raised in the test's own thread
            self.error = error
        finally:
            connections.close_all()


def signed_in(user):
    client = APIClient()
    client.force_login(user)
    return client


def another_connection_is_waiting_on_a_lock() -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
            "AND pid <> pg_backend_pid() AND wait_event_type = 'Lock'"
        )
        return cursor.fetchone()[0] > 0


def waited_on_a_lock(thread: Request) -> bool:
    deadline = time.monotonic() + PATIENCE
    while time.monotonic() < deadline:
        if another_connection_is_waiting_on_a_lock():
            return True
        thread.join(0.01)
        if not thread.is_alive():
            return another_connection_is_waiting_on_a_lock()
    raise AssertionError(f"{thread.name} neither waited on a lock nor finished within {PATIENCE}s")


def held(real, first_holds, go_on):
    """``real``, except that the first request, on reaching it, stops until ``go_on``."""

    def wrapper(*args, **kwargs):
        if threading.current_thread().name == FIRST:
            first_holds.set()
            if not go_on.wait(PATIENCE):
                raise AssertionError(f"the second request was not started within {PATIENCE}s")
        return real(*args, **kwargs)

    return wrapper


SOURCES = {
    "document": {
        "deletion": document_deletion,
        "serializer": "LinkedDocumentSerializer",
        "links": ApplicationDocument,
        "model": Document,
        "make": lambda user: make_document(user),
        "link_url": documents_url,
        "body": lambda source: {"document": str(source.pk), "kind": "job_ad"},
        "delete_url": lambda source: f"/api/documents/{source.pk}",
    },
    "meeting": {
        "deletion": meeting_deletion,
        "serializer": "LinkedMeetingSerializer",
        "links": ApplicationMeeting,
        "model": Meeting,
        "make": lambda user: make_meeting(),
        "link_url": meetings_url,
        "body": lambda source: {"meeting": str(source.pk)},
        "delete_url": lambda source: f"/api/meetings/{source.pk}",
    },
}


def add_a_chunk(kind, source):
    """One chunk of the source, stamped as ingestion stamps it, so a narrowing link has a chunk to
    re-stamp under the row lock while the delete waits, or finds deleted."""
    ContentChunk.objects.create(
        source_type=kind, source_id=source.pk, chunk_index=0, chunk_text="SYNTHETIC PASSAGE.",
        embedding=[0.0] * settings.EMBEDDING_DIMENSION, embedding_model="stub-embed",
        embedding_dimension=settings.EMBEDDING_DIMENSION, visible_to_roles=list(source.visible_to_roles),
    )


def run_race(monkeypatch, kind, first, linker, employee, administrator):
    """``linker`` owns the application and links; the Administrator, who holds manage_documents and
    manage_meetings, deletes. ``first`` names which of the two takes the row first. The source is
    visible to the Applicant role, so an Applicant's link leaves it as it is, and an Administrator's
    narrows it to Administrators and re-stamps its chunk (C-15), both under the row lock."""
    source_rules = SOURCES[kind]
    owner = employee if linker == "employee" else administrator
    application = make_application(owner)
    source = source_rules["make"](employee)
    add_a_chunk(kind, source)
    first_holds, go_on = threading.Event(), threading.Event()

    if first == "delete":
        # The deletion module's ContentChunk, whose objects.filter the deletion reaches just after
        # it has locked the source's row.
        deletion = source_rules["deletion"]
        chunks = SimpleNamespace(objects=SimpleNamespace(
            filter=held(deletion.ContentChunk.objects.filter, first_holds, go_on)
        ))
        monkeypatch.setattr(deletion, "ContentChunk", chunks)
    else:
        # The link's reply, built inside the view's transaction after the insert, with the row
        # still locked.
        name = source_rules["serializer"]
        monkeypatch.setattr(application_views, name, held(getattr(application_views, name), first_holds, go_on))

    link = (signed_in(owner), "post", source_rules["link_url"](application.pk), source_rules["body"](source))
    delete = (signed_in(administrator), "delete", source_rules["delete_url"](source), None)
    first_request, second_request = (delete, link) if first == "delete" else (link, delete)

    one = Request(FIRST, *first_request)
    one.start()
    assert first_holds.wait(PATIENCE), "the first request never reached its hold"
    two = Request(SECOND, *second_request)
    two.start()
    waited = waited_on_a_lock(two)
    go_on.set()
    for thread in (one, two):
        thread.join(PATIENCE)
    assert not [thread.name for thread in (one, two) if thread.is_alive()]
    assert waited, "the second request did not wait for the row the first one holds"
    for thread in (one, two):
        if thread.error is not None:
            raise thread.error
    link_reply = one.response if first == "link" else two.response
    delete_reply = one.response if first == "delete" else two.response
    return source_rules, source, link_reply, delete_reply


LINKERS = ["employee", "administrator"]


@pytest.mark.parametrize("linker", LINKERS)
@pytest.mark.parametrize("kind", list(SOURCES))
def test_a_link_racing_a_delete_that_took_the_row_first_is_the_404_not_a_500(monkeypatch, employee, administrator,
                                                                               kind, linker):
    rules, source, link_reply, delete_reply = run_race(monkeypatch, kind, "delete", linker, employee, administrator)

    assert delete_reply.status_code == 204
    assert link_reply.status_code == 404, link_reply.content
    assert link_reply.json() == {"detail": "No Application matches the given query."}
    assert not rules["model"].objects.filter(pk=source.pk).exists()
    assert not rules["links"].objects.exists()
    assert not ContentChunk.objects.filter(source_id=source.pk).exists()


@pytest.mark.parametrize("linker", LINKERS)
@pytest.mark.parametrize("kind", list(SOURCES))
def test_a_delete_racing_a_link_that_took_the_row_first_removes_the_new_link(monkeypatch, employee, administrator,
                                                                               kind, linker):
    rules, source, link_reply, delete_reply = run_race(monkeypatch, kind, "link", linker, employee, administrator)

    assert link_reply.status_code == 201, link_reply.content
    assert delete_reply.status_code == 204
    assert not rules["model"].objects.filter(pk=source.pk).exists()
    assert not rules["links"].objects.exists()
    assert not ContentChunk.objects.filter(source_id=source.pk).exists()
