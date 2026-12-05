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

Since C-19 (S3-0d) the Applicant may delete a document they uploaded. The delete refuses at once
from the looked-up row, and decides to allow under the row lock, re-reading the document through
the caller's scope (Benjamin's ruling of 5 December 2026). Two tests race the uploader's delete
against the Administrator's narrowing link: when the link takes the row first, the uploader's
delete is the 404 and deletes nothing, since the document has left their scope. One races two
deletes of one document: the second waits, and is the 404. The last holds the row while an
Applicant asks to delete another Applicant's upload: the 403 comes at once, with the row still held.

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
from django.db import connection, connections, transaction
from rest_framework.test import APIClient

import apps.api.application_views as application_views
import apps.documents.deletion as document_deletion
import apps.meetings.deletion as meeting_deletion
from apps.api.tests.cr02_routes import documents_url, meetings_url
from apps.api.views import CanManageDocuments
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import make_application, make_document, make_meeting
from apps.core.constants import DELETE_OWN_DOCUMENTS_PERMISSION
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


def run_race(monkeypatch, kind, first, linker, employee, administrator, *, deleter=None):
    """``linker`` owns the application and links; the Administrator, who holds manage_documents and
    manage_meetings, deletes, unless ``deleter`` names another user (C-19: the Applicant, who
    uploaded the source). ``first`` names which of the two takes the row first. The source is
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
    delete = (signed_in(deleter or administrator), "delete", source_rules["delete_url"](source), None)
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


# --- C-19 (S3-0d): the uploader's delete is decided under the same row lock --------------------------


def test_an_uploaders_delete_waiting_on_a_link_that_narrows_it_away_is_the_404_and_deletes_nothing(
    monkeypatch, employee, administrator
):
    """C-19 design item 5. The Applicant uploaded the document; the Administrator links it to its own
    application, which narrows it to Administrators, and holds the row. The Applicant's delete found
    the document through its scope before the link committed, and then waits for the row. Its
    decision is made under the lock, on the row read again through the scope, so once the link
    commits the document is outside the Applicant's scope: the 404 an unknown id gets, and the
    document, its chunk and the new link all stay. Decided on the row its lookup found, the delete
    would have removed a document its uploader can no longer see."""
    rules, source, link_reply, delete_reply = run_race(
        monkeypatch, "document", "link", "administrator", employee, administrator, deleter=employee
    )

    assert link_reply.status_code == 201, link_reply.content
    assert delete_reply.status_code == 404, delete_reply.content
    assert delete_reply.json() == {"detail": "No Document matches the given query."}
    assert Document.objects.get(pk=source.pk).visible_to_roles == [administrator.role.role_name]
    assert ApplicationDocument.objects.filter(document_id=source.pk).exists()
    assert ContentChunk.objects.filter(source_id=source.pk).exists()


def test_an_uploaders_delete_that_took_the_row_first_is_the_204_and_the_link_the_404(
    monkeypatch, employee, administrator
):
    """The other order: the Applicant's delete of their own upload holds the row, so the
    Administrator's link waits, finds the document gone, and is the 404, writing nothing."""
    rules, source, link_reply, delete_reply = run_race(
        monkeypatch, "document", "delete", "administrator", employee, administrator, deleter=employee
    )

    assert delete_reply.status_code == 204, delete_reply.content
    assert link_reply.status_code == 404, link_reply.content
    assert not Document.objects.filter(pk=source.pk).exists()
    assert not ApplicationDocument.objects.exists()
    assert not ContentChunk.objects.filter(source_id=source.pk).exists()


def test_a_delete_waiting_on_another_delete_of_the_same_document_is_the_404(monkeypatch, employee, administrator):
    """The consequence C-19's design item 5 names. The Administrator's delete holds the row; the
    uploader's delete of the same document found it through its scope and waits. Once the first
    commits, the second, deciding under the lock on the row read again, finds nothing: the 404 an
    unknown id gets, where before C-19 the route answered it with a second 204."""
    document = make_document(employee)
    add_a_chunk("document", document)
    first_holds, go_on = threading.Event(), threading.Event()
    chunks = SimpleNamespace(objects=SimpleNamespace(
        filter=held(document_deletion.ContentChunk.objects.filter, first_holds, go_on)
    ))
    monkeypatch.setattr(document_deletion, "ContentChunk", chunks)
    url = f"/api/documents/{document.pk}"

    one = Request(FIRST, signed_in(administrator), "delete", url)
    one.start()
    assert first_holds.wait(PATIENCE), "the first delete never reached its hold"
    two = Request(SECOND, signed_in(employee), "delete", url)
    two.start()
    waited = waited_on_a_lock(two)
    go_on.set()
    for thread in (one, two):
        thread.join(PATIENCE)
    assert not [thread.name for thread in (one, two) if thread.is_alive()]
    assert waited, "the second delete did not wait for the row the first one holds"
    for thread in (one, two):
        if thread.error is not None:
            raise thread.error

    assert one.response.status_code == 204
    assert two.response.status_code == 404, two.response.content
    assert two.response.json() == {"detail": "No Document matches the given query."}
    assert not Document.objects.filter(pk=document.pk).exists()


# --- C-19 (S3-0d): a refusal is given at once, before the row lock (Benjamin, 5 December 2026) -------


ANSWERED_AT_ONCE = 5  # seconds: far above a 403's time, far below PATIENCE


class RowHolder(threading.Thread):
    """Hold a document's row lock in a transaction on its own connection until ``go_on``, as a
    reprocess, a link or another delete holds it while it works."""

    def __init__(self, document):
        super().__init__(name="row holder", daemon=True)
        self.document = document
        self.holding, self.go_on = threading.Event(), threading.Event()
        self.error: BaseException | None = None

    def run(self):
        try:
            with transaction.atomic():
                Document.objects.select_for_update().get(pk=self.document.pk)
                self.holding.set()
                if not self.go_on.wait(PATIENCE):
                    raise AssertionError(f"the row holder was not released within {PATIENCE}s")
        except BaseException as error:  # re-raised in the test's own thread
            self.error = error
        finally:
            connections.close_all()


def test_a_refused_delete_is_the_403_at_once_while_another_transaction_holds_the_row(employee, second_employee):
    """Benjamin's ruling on C-19's design item 5, 5 December 2026: a refusal is given from the
    looked-up row before the lock. An Applicant, who holds ``delete_own_documents``, asks to delete
    another Applicant's upload, which they read, while another transaction holds its row. The 403
    comes while the row is still held, so no thread waits for it, and nothing is deleted. Decided
    only under the lock, the refusal waited until the holder let go."""
    document = make_document(second_employee)
    add_a_chunk("document", document)
    assert DELETE_OWN_DOCUMENTS_PERMISSION in set(employee.role.permissions.values_list("permission_name", flat=True))
    holder = RowHolder(document)
    refused = Request(SECOND, signed_in(employee), "delete", f"/api/documents/{document.pk}")
    holder.start()
    try:
        assert holder.holding.wait(PATIENCE), "the holder never took the row"
        refused.start()
        refused.join(ANSWERED_AT_ONCE)
        answered_at_once = not refused.is_alive()
        held_throughout = holder.is_alive() and not holder.go_on.is_set()
    finally:
        holder.go_on.set()  # whatever was seen, so that no thread is left waiting
        holder.join(PATIENCE)
        if refused.ident is not None:
            refused.join(PATIENCE)
    for thread in (holder, refused):
        if thread.error is not None:
            raise thread.error

    assert answered_at_once, "the refused delete waited for the row instead of answering 403 at once"
    assert held_throughout, "the row was not held while the refusal was given"
    assert refused.response.status_code == 403, refused.response.content
    assert refused.response.json() == {"detail": CanManageDocuments.message}
    assert Document.objects.filter(pk=document.pk).exists()
    assert ContentChunk.objects.filter(source_id=document.pk).exists()
