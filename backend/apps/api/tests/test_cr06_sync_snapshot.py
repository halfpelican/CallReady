"""CallReady CR-06 (S2-5): the sync reads one snapshot of the data (the S2-5 brief's point 10).

The phone replaces its cache with the reply (C-12, "The cache"), so the reply must be one state of
the data, never part before and part after a write that lands while the sync is being read.
``apps/api/application_sync.py`` runs its reads in one transaction whose first statement is
``SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`` (its docstring, "One snapshot").

**Inside the reads**, the first test checks the isolation and the read-only mode as the database
reports them, that the SET TRANSACTION comes straight after the BEGIN, that the token's lookup comes
before it and the role's read after it, and that the request makes ten statements in all.

**``transaction=True``**, because only there is the sync's block the outermost transaction, as it is
in production: an ordinary ``django_db`` test runs inside a transaction of Django's ``TestCase`` that
has already run queries, where the isolation cannot be set (``test_cr06_sync.py`` pins what the
route does there). Here every write commits for real, the writer's own on a connection of its own,
and ``serialized_rollback`` restores the rows the migrations seeded.

**How "in the middle of a sync" is made real, without timing.** The sync reads the applications,
then the contacts. The test wraps its read of the contacts: the first time it is reached, another
thread, on its own database connection, writes and commits a change to the very rows the sync is
reading, and only once that commit is done does the sync go on to read the contacts, the numbers and
the links. Reading takes no row lock, so the writer never waits for the sync.

- **With the snapshot**, the reply is the state before the write, whole: the old title, the old
  contact list, the number the writer deleted, and not the application it created. A second sync
  then shows the state after the write, whole, so the write did commit.
- **Without it** (the negative control: the first statement replaced by a plain ``SELECT 1``, so the
  transaction keeps PostgreSQL's default READ COMMITTED), the same write gives a reply that mixes the
  two: the application as it was, with the contact list as it became. The test would catch the
  snapshot's loss.

**What this does not show:** a write that lands between the token's lookup, which runs before the
sync's transaction, and the transaction's first read. Such a write is simply in the snapshot, whole,
which is what the phone needs; the token's own state is judged before any of it.

The one number typed here is on the phone's fiction allow-list, which the last test checks.
"""

from __future__ import annotations

import threading

import pytest
from django.db import connection, connections, transaction
from django.test.utils import CaptureQueriesContext

from apps.api import application_sync
from apps.api.tests.cr06_routes import SYNC_URL, make_token, token_client
from apps.applications.models import Application, Contact, PhoneNumber
from apps.applications.phone_numbers import normalise_phone_number
from apps.applications.tests.builders import make_application, make_contact, make_phone_number
from apps.applications.tests.test_phone_number_cases import phones_allow_list

pytestmark = pytest.mark.django_db(transaction=True, serialized_rollback=True)

PATIENCE = 30
# The one number this file types, on the phone's fiction allow-list (test_the_number_here_is_a_fiction_number).
MOBILE = "0491 570 156"
ORIGINAL_TITLE = "Graduate Data Analyst"
RENAMED_TITLE = "Renamed while the phone was syncing"
ADDED_CONTACT = "Added while the phone was syncing"
CREATED_TITLE = "Created while the phone was syncing"


class Writer(threading.Thread):
    """``write``, run in a thread of its own and so on its own database connection, which commits
    whatever it writes; closed when it ends. What it raised is kept for the test."""

    def __init__(self, write):
        super().__init__(name="writer", daemon=True)
        self.write = write
        self.error: BaseException | None = None

    def run(self):
        try:
            self.write()
        except BaseException as error:  # re-raised in the test's own thread
            self.error = error
        finally:
            connections.close_all()


def commit_elsewhere(write):
    writer = Writer(write)
    writer.start()
    writer.join(PATIENCE)
    assert not writer.is_alive(), f"the writer did not finish within {PATIENCE}s"
    if writer.error is not None:
        raise writer.error


@pytest.fixture
def owned(session_client):
    """The caller's application, with one contact holding one number, and the caller's token."""
    user = session_client.user
    application = make_application(user, role_title=ORIGINAL_TITLE)
    contact = make_contact(application)
    number = make_phone_number(contact, MOBILE, label="mobile")
    _, token = make_token(user)
    return user, application, contact, number, token


def write_in_the_middle_of_the_sync(monkeypatch, owner, application, number):
    """Wrap the sync's read of the contacts so that, the first time it is reached, another
    connection commits: the application renamed, a contact added to it, its one number deleted, and
    a second application created. Returns the list of times the write ran, for the test to check."""
    real = application_sync.read_contacts
    ran = []

    def write():
        with transaction.atomic():
            Application.objects.filter(pk=application.pk).update(role_title=RENAMED_TITLE)
            Contact.objects.create(application_id=application.pk, name=ADDED_CONTACT)
            PhoneNumber.objects.filter(pk=number.pk).delete()
            make_application(owner, role_title=CREATED_TITLE)

    def read_contacts(user):
        if not ran:
            commit_elsewhere(write)
            ran.append(True)
        return real(user)

    monkeypatch.setattr(application_sync, "read_contacts", read_contacts)
    return ran


def picture(body):
    """What the phone would cache: each application's title, its contacts' names and their numbers."""
    return [
        (entry["role_title"], [(contact["name"], [n["e164"] for n in contact["phone_numbers"]])
                               for contact in entry["contacts"]])
        for entry in body
    ]


def test_the_reads_run_in_one_repeatable_read_read_only_transaction_opened_for_them(owned, monkeypatch):
    """Inside the sync's reads, the transaction is REPEATABLE READ and READ ONLY; its first statement
    is the one that made it so, straight after the BEGIN that opened it, and the token's lookup ran
    before it, in autocommit."""
    *_, token = owned
    seen = {}
    real = application_sync.read_applications

    def read_applications(user):
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_isolation")
            seen["isolation"] = cursor.fetchone()[0]
            cursor.execute("SHOW transaction_read_only")
            seen["read only"] = cursor.fetchone()[0]
        seen["in a transaction"] = connection.in_atomic_block
        return real(user)

    monkeypatch.setattr(application_sync, "read_applications", read_applications)
    with CaptureQueriesContext(connection) as queries:
        response = token_client(token).get(SYNC_URL)

    assert response.status_code == 200, response.content
    assert seen == {"isolation": "repeatable read", "read only": "on", "in a transaction": True}
    statements = [query["sql"] for query in queries.captured_queries]
    begin = statements.index("BEGIN")
    assert statements[begin + 1] == application_sync.SNAPSHOT_STATEMENT, statements
    assert any('"device_tokens"' in sql for sql in statements[:begin]), statements
    assert statements.count("BEGIN") == 1 and statements[-1] == "COMMIT", statements
    # The role is read inside the snapshot, after the SET TRANSACTION: the one statement that reads
    # the users row (the token's lookup joins it otherwise). Read before the transaction, the role
    # and the rows it scopes could come from two states.
    [role_read] = [index for index, sql in enumerate(statements) if 'FROM "users"' in sql]
    assert begin + 1 < role_read < len(statements) - 1, statements
    # Ten statements as Django logs them, besides the two SHOWs this test adds: the token's lookup,
    # BEGIN, the SET TRANSACTION, the role, the five reads and the COMMIT. test_cr06_sync.py counts
    # nine inside the test runner's own transaction, where a savepoint takes the place of the BEGIN
    # and the SET, and its release that of the COMMIT.
    assert len([sql for sql in statements if not sql.startswith("SHOW ")]) == 10, statements


def test_a_write_committed_in_the_middle_of_a_sync_is_not_in_its_reply(owned, monkeypatch):
    user, application, contact, number, token = owned
    ran = write_in_the_middle_of_the_sync(monkeypatch, user, application, number)

    during = token_client(token).get(SYNC_URL)

    assert ran == [True]
    assert during.status_code == 200, during.content
    # The state before the write, whole.
    assert picture(during.json()) == [(ORIGINAL_TITLE, [(contact.name, [normalise_phone_number(MOBILE)])])]
    # The write did commit: the next sync is the state after it, whole.
    after = token_client(token).get(SYNC_URL)
    assert picture(after.json()) == [
        (CREATED_TITLE, []),
        (RENAMED_TITLE, sorted([(ADDED_CONTACT, []), (contact.name, [])])),
    ]


def test_without_the_snapshot_the_same_write_mixes_two_states(owned, monkeypatch):
    """The negative control: the first statement is a plain ``SELECT 1``, so the transaction is READ
    COMMITTED, each read sees what had committed when it began, and the reply joins the application
    as it was before the write to its contacts and numbers as they were after it."""
    user, application, contact, number, token = owned
    monkeypatch.setattr(application_sync, "SNAPSHOT_STATEMENT", "SELECT 1")
    ran = write_in_the_middle_of_the_sync(monkeypatch, user, application, number)

    during = token_client(token).get(SYNC_URL)

    assert ran == [True]
    assert during.status_code == 200, during.content
    assert picture(during.json()) == [
        (ORIGINAL_TITLE, sorted([(ADDED_CONTACT, []), (contact.name, [])])),
    ]


@pytest.mark.django_db  # touches no row: the module's transaction=True is not needed here
def test_the_number_here_is_a_fiction_number():
    """The one number this file types normalises to one on the phone's allow-list, read from
    ``AcmaFictionNumbers.kt`` (the root CLAUDE.md allows no real personal data anywhere)."""
    assert normalise_phone_number(MOBILE) in phones_allow_list()
