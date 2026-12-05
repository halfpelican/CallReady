"""applications 0004: the role "Employee" becomes "Applicant" (CallReady C-18, S3-0b).

The migration renames the ``roles`` row in place and replaces the old name with the new, element by
element, in ``visible_to_roles`` on ``documents``, ``meetings`` and ``content_chunks``, in one
transaction. It refuses before writing anything, and checks again before commit. C-18's condition 5
lists what its test must prove. Each point below is a test in this file, and every one that moves the
database does it through the migration executor, in both directions where both apply, never only by
calling the migration's functions:

- **The row renamed in place, its permissions untouched,** the role still holding exactly its two
  codes, its users still pointing at it; **both description branches,** the seed's text rewritten and
  restored, an edited one left alone both ways; **a list holding the old name twice; Administrator-only
  rows untouched; meetings and summary passages included; a chunk whose source no longer exists renamed
  too; row counts unchanged; forward then reverse restoring the start exactly.**
- **Each refusal, in each table, writing nothing,** forward and reverse, with a message that gives
  counts and names the fix, and no title, text or identifier; and the check after the writes rolling
  them back.
- **Every role reads the same rows before and after:** "before" computed with the role mapping as
  documents 0015 froze it, "after" with the live ``scoped_documents``, ``scoped_meetings`` and
  ``scoped_chunks``.
- **End to end,** an Applicant session and an Administrator session list, search and ask over the ids
  their role read before the rename.
- **The migration order:** its four dependencies, its place after documents 0011 and 0015 on a clean
  start, and a roll-back of ``documents`` below 0015 or of ``accounts`` below 0013 reversing it first.
- **After the rename,** with the names as they are now: an upload naming no visibility is stamped
  ``["Applicant", "Administrator"]``; an upload whose list leaves out the uploader's own role is still
  refused with 403; a link from an Applicant session narrows to ``["Applicant"]`` with no permission.
- **``makemigrations --check`` is clean,** for every app, with both migrations in place.

**Since C-19 (S3-0d) this migration is not the leaf of ``applications``.** ``applications 0005``, the
``delete_own_documents`` seed, depends on it, so a move below the rename reverses that seed first and
the leaf applies it again with a new row id. The tests that stand at THIS read the base role's two
codes as before; a test that returns to the leaf goes to ``applications_leaf()``; and the test that
crosses 0005 compares each role's permissions by code. ``test_migration_0005_delete_own_documents.py``
tests the seed itself.

Every title and text is synthetic. The answer path runs on a stub service: no network, no key.
"""

import ast
import importlib
import io
import uuid
from math import sqrt

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder

import apps.ai
from apps.accounts.models import Role, RolePermission
from apps.ai.base import EmbeddingResult, Statement, StatementList
from apps.ai.testing import STUB_EMBEDDING_MODEL
from apps.api.tests.cr02_routes import documents_url, meetings_url
from apps.applications.tests.builders import make_application, make_document, make_meeting
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    CONTRIBUTE_CONTENT_PERMISSION,
    DELETE_OWN_DOCUMENTS_PERMISSION,
    MANAGE_DOCUMENTS_PERMISSION,
    MANAGE_MEETINGS_PERMISSION,
    RELEVANCE_THRESHOLD,
    SOURCE_TYPES,
    VIEW_KNOWLEDGE_MAP_PERMISSION,
)
from apps.core.tests.migration_executor import migrate_app_to
from apps.documents.models import ContentChunk, Document
from apps.meetings.models import Meeting
from apps.retrieval.scoping import scoped_chunks, scoped_documents, scoped_meetings

pytestmark = pytest.mark.django_db

rename = importlib.import_module("apps.applications.migrations.0004_rename_employee_to_applicant")
seed_roles = importlib.import_module("apps.accounts.migrations.0002_seed_roles")
# The role mapping as it stood before the rename, frozen in documents 0015 on 13 November 2026.
FROZEN_EFFECTIVE_ROLES = importlib.import_module("apps.documents.migrations.0015_departments").EFFECTIVE_ROLES

THIS = ("applications", "0004_rename_employee_to_applicant")
BEFORE = ("applications", "0003_device_tokens")
FORWARD, REVERSE = "forward", "reverse"
DIRECTIONS = (FORWARD, REVERSE)

# The two names, pinned on purpose: this file tests the rename itself, so it does not take either
# from the code it tests. The first test holds them equal to the migration's and the constant.
EMPLOYEE = "Employee"
APPLICANT = "Applicant"
ADMINISTRATOR = ADMINISTRATOR_ROLE_NAME
# accounts 0002's description of the base role, and the one C-18 gives the renamed role.
DESCRIPTION_BEFORE = dict(seed_roles.ROLES)[EMPLOYEE]
DESCRIPTION_AFTER = "Can keep applications and add, search and ask about documents and calls"
ADMINISTRATOR_DESCRIPTION = dict(seed_roles.ROLES)[ADMINISTRATOR]
EDITED_DESCRIPTION = "A synthetic description someone edited by hand"
# Fits roles.role_name's 32 characters, and no role is called it.
SYNTHETIC_ROLE = "Synthetic third role"
# The base role's codes while the database stands at the rename, BEFORE or THIS: applications 0005
# (C-19), which depends on the rename, gives both roles delete_own_documents only once it is applied,
# so at the leaf the base role holds that third code too.
BASE_ROLE_CODES = {CONTRIBUTE_CONTENT_PERMISSION, VIEW_KNOWLEDGE_MAP_PERMISSION}
BASE_ROLE_CODES_AT_THE_LEAF = BASE_ROLE_CODES | {DELETE_OWN_DOCUMENTS_PERMISSION}

DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
SEARCH_TERM = "numbatware"
QUESTION = "What did the numbatware material say?"


def _wide(*components):
    return list(components) + [0.0] * (settings.EMBEDDING_DIMENSION - len(components))


QUERY = _wide(1.0)
NEAR = 0.95
assert RELEVANCE_THRESHOLD < NEAR - 0.10
NEAR_QUERY = _wide(NEAR, sqrt(1.0 - NEAR * NEAR))


def applied():
    return set(MigrationRecorder(connection).applied_migrations())


def applications_leaf():
    """The leaf of ``applications``, read from the graph: since C-19 it is applications 0005, which
    depends on this migration, so THIS is no longer the leaf the rest of the suite expects."""
    [leaf] = [node for node in MigrationLoader(None, ignore_no_migrations=True).graph.leaf_nodes()
              if node[0] == "applications"]
    return leaf


def step(direction):
    """``(old, new, start, target)``: the name the step replaces, the one it writes, the node the
    database stands at before it, and the node that runs it."""
    if direction == FORWARD:
        return EMPLOYEE, APPLICANT, BEFORE, THIS
    return APPLICANT, EMPLOYEE, THIS, BEFORE


def stand_at(direction):
    """Put the database where ``direction``'s step starts; return ``step(direction)``."""
    old, new, start, target = step(direction)
    migrate_app_to(start)
    return old, new, start, target


def snapshot(*, permissions_by_name=False):
    """Every row the rename could touch, and nothing read through role logic.

    Each role's permissions are read by row id, unless ``permissions_by_name``: a test that moves the
    executor across applications 0005 (C-19) reverses and reapplies its seed, which creates the
    ``delete_own_documents`` row again with a new id, so it compares each role's codes by name."""
    permission = "permission__permission_name" if permissions_by_name else "permission_id"
    return {
        "roles": sorted(Role.objects.values_list("pk", "role_name", "description")),
        "role_permissions": sorted(RolePermission.objects.values_list("role_id", permission)),
        "users": sorted(get_user_model().objects.values_list("pk", "role_id")),
        "documents": sorted(Document.objects.values_list("pk", "visible_to_roles")),
        "meetings": sorted(Meeting.objects.values_list("pk", "visible_to_roles")),
        "chunks": sorted(ContentChunk.objects.values_list(
            "pk", "source_type", "source_id", "ai_generated", "visible_to_roles")),
    }


def replaced(roles, old, new):
    return [new if role == old else role for role in roles]


def renamed(rows, old, new):
    """``rows`` from ``snapshot()`` with each row's last field, its list, renamed element by element."""
    return [(*row[:-1], replaced(row[-1], old, new)) for row in rows]


def permission_codes(role_pk):
    return set(RolePermission.objects.filter(role_id=role_pk).values_list("permission__permission_name", flat=True))


class Corpus:
    """Documents, meetings and chunks naming the base role ``base``, written while the ``roles`` table
    calls it that. Each chunk equals its source's list, as ingestion stamps it, unless a test changes it."""

    def __init__(self, uploader, base, *, orphans=True):
        self.uploader = uploader
        self.base = base
        self.documents = {
            "base": self._document("Synthetic note for the base role", [base]),
            "both": self._document("Synthetic notice for both roles", [base, ADMINISTRATOR]),
            "both reversed": self._document("Synthetic notice, administrator first", [ADMINISTRATOR, base]),
            "twice": self._document("Synthetic note naming the base role twice", [base, base]),
            "administrator": self._document("Synthetic board pack", [ADMINISTRATOR]),
            "nobody": self._document("Synthetic note nobody reads", []),
        }
        self.meetings = {
            "both": make_meeting(title="Synthetic call both roles read", visible_to_roles=[base, ADMINISTRATOR]),
            "base": make_meeting(title="Synthetic call the base role reads", visible_to_roles=[base]),
            "administrator": make_meeting(title="Synthetic board call", visible_to_roles=[ADMINISTRATOR]),
        }
        self.chunks = {}
        for name, document in self.documents.items():
            self.chunks[("document", name)] = self._chunk(DOCUMENT_SOURCE_TYPE, document, 0)
        for name, meeting in self.meetings.items():
            self.chunks[("meeting", name)] = self._chunk(MEETING_SOURCE_TYPE, meeting, 0)
            # A summary passage: the meeting's source id, marked AI-generated (FR-16, D-125).
            self.chunks[("summary", name)] = self._chunk(MEETING_SOURCE_TYPE, meeting, 1, ai_generated=True)
        if orphans:
            # Chunks whose source no longer exists: renamed, and never compared with a source.
            self.chunks[("orphan", "base")] = self._orphan([base])
            self.chunks[("orphan", "administrator")] = self._orphan([ADMINISTRATOR])

    def _document(self, title, roles):
        return make_document(self.uploader, title=title, text=f"SYNTHETIC TEXT. {title}.", visible_to_roles=roles)

    @staticmethod
    def _chunk(source_type, source, index, *, ai_generated=False):
        return ContentChunk.objects.create(
            source_type=source_type, source_id=source.pk, chunk_index=index,
            chunk_text=f"SYNTHETIC PASSAGE {index} about {SEARCH_TERM}: {source.title}.",
            embedding=NEAR_QUERY, embedding_model=STUB_EMBEDDING_MODEL,
            embedding_dimension=settings.EMBEDDING_DIMENSION,
            visible_to_roles=list(source.visible_to_roles), ai_generated=ai_generated,
        )

    @staticmethod
    def _orphan(roles):
        return ContentChunk.objects.create(
            source_type=DOCUMENT_SOURCE_TYPE, source_id=uuid.uuid4(), chunk_index=0,
            chunk_text=f"SYNTHETIC PASSAGE of a deleted document about {SEARCH_TERM}.",
            embedding=NEAR_QUERY, embedding_model=STUB_EMBEDDING_MODEL,
            embedding_dimension=settings.EMBEDDING_DIMENSION, visible_to_roles=list(roles),
        )

    def traces(self):
        """Every title, text and identifier a refusal's message must not carry."""
        rows = [*self.documents.values(), *self.meetings.values()]
        found = {row.title for row in rows} | {str(row.pk) for row in rows}
        found |= {chunk.chunk_text for chunk in self.chunks.values()}
        found |= {str(chunk.pk) for chunk in self.chunks.values()}
        found |= {str(chunk.source_id) for chunk in self.chunks.values()}
        return found


def stored(row):
    return type(row).objects.values_list("visible_to_roles", flat=True).get(pk=row.pk)


# --- The names, and the migration order --------------------------------------------------------------


def test_the_pinned_names_are_the_migrations_and_the_constants():
    assert (rename.RENAMED_FROM, rename.RENAMED_TO, rename.KEPT) == (EMPLOYEE, APPLICANT, ADMINISTRATOR)
    assert APPLICANT == APPLICANT_ROLE_NAME
    assert (rename.DESCRIPTION_BEFORE, rename.DESCRIPTION_AFTER) == (DESCRIPTION_BEFORE, DESCRIPTION_AFTER)
    # Frozen, as C-18 requires: the migration imports nothing but Django's migrations module.
    tree = ast.parse(open(rename.__file__, encoding="utf-8").read())
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert imported == {"django.db"}


def test_the_rename_follows_what_it_must_and_a_roll_back_below_those_reverses_it_first():
    """Its four dependencies, as C-18 names them. On a clean start it runs after documents 0011 and
    0015, whose frozen code reads the old name, and after the role seed and the choices. Because it
    depends on accounts 0013 and documents 0015, moving either app below them reverses it first."""
    executor = MigrationExecutor(connection)
    graph = executor.loader.graph
    assert sorted(graph.nodes[THIS].dependencies) == sorted([
        ("applications", "0003_device_tokens"), ("accounts", "0013_role_name_choices"),
        ("documents", "0015_departments"), ("meetings", "0002_visible_to_roles"),
    ])
    plan = [(migration.app_label, migration.name)
            for migration, _ in executor.migration_plan(graph.leaf_nodes(), clean_start=True)]
    for earlier in (("accounts", "0002_seed_roles"), ("accounts", "0013_role_name_choices"),
                    ("documents", "0011_grown_marks_withheld_tags"), ("documents", "0015_departments"),
                    ("meetings", "0002_visible_to_roles"), ("applications", "0003_device_tokens")):
        assert plan.index(earlier) < plan.index(THIS), earlier
    for later_reversed in (("accounts", "0013_role_name_choices"), ("documents", "0015_departments"),
                           ("documents", "0011_grown_marks_withheld_tags")):
        assert THIS in graph.backwards_plan(later_reversed), later_reversed


def test_makemigrations_finds_nothing_to_write():
    """accounts 0013 carries the role name's new choices, so models and migrations agree."""
    output = io.StringIO()
    call_command("makemigrations", "--check", "--dry-run", stdout=output, stderr=output)  # exits 1 if not
    assert "No changes detected" in output.getvalue()


@pytest.mark.parametrize("below", [("documents", "0014_merge_fr16_and_d128"), ("accounts", "0012_user_picture")],
                         ids=["documents", "accounts"])
def test_moving_an_app_below_what_the_rename_needs_reverses_it_and_the_leaf_applies_it_again(employee, below):
    """Since C-19, applications 0005 depends on the rename, so the move reverses it first and the leaf
    applies it again after the rename. Its seed's row then has a new id, so each role's permissions are
    compared by code (``snapshot(permissions_by_name=True)``); every other row as before."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # documents 0015 and 0016 alter tables
    corpus = Corpus(employee, APPLICANT)
    start = snapshot(permissions_by_name=True)
    assert permission_codes(employee.role_id) == BASE_ROLE_CODES_AT_THE_LEAF  # the premise
    leaf = next(node for node in MigrationExecutor(connection).loader.graph.leaf_nodes() if node[0] == below[0])

    migrate_app_to(below)
    assert THIS not in applied() and applications_leaf() not in applied()
    assert Role.objects.get(pk=employee.role_id).role_name == EMPLOYEE
    assert permission_codes(employee.role_id) == BASE_ROLE_CODES
    assert stored(corpus.documents["both"]) == [EMPLOYEE, ADMINISTRATOR]
    assert stored(corpus.chunks[("summary", "both")]) == [EMPLOYEE, ADMINISTRATOR]

    migrate_app_to(leaf)
    assert THIS in applied() and applications_leaf() in applied()
    assert snapshot(permissions_by_name=True) == start


# --- Forward and reverse, through the executor --------------------------------------------------------


def test_the_forward_renames_in_place_and_the_reverse_restores_the_start_exactly(employee, administrator):
    migrate_app_to(BEFORE)
    base = Role.objects.get(pk=employee.role_id)
    assert (base.role_name, base.description) == (EMPLOYEE, DESCRIPTION_BEFORE)  # the seed's, restored
    assert permission_codes(base.pk) == BASE_ROLE_CODES
    corpus = Corpus(employee, EMPLOYEE)
    start = snapshot()

    migrate_app_to(THIS)
    after = snapshot()

    # The row: the same id, the new name and the new description; its permissions and its users
    # are untouched, and the Administrator's row is as it was.
    assert after["roles"] == sorted([
        (base.pk, APPLICANT, DESCRIPTION_AFTER), (administrator.role_id, ADMINISTRATOR, ADMINISTRATOR_DESCRIPTION),
    ])
    assert permission_codes(base.pk) == BASE_ROLE_CODES
    assert (after["role_permissions"], after["users"]) == (start["role_permissions"], start["users"])
    # Every list: the old name replaced element by element, order and length kept, and nothing else
    # touched. The counts are unchanged.
    for table in ("documents", "meetings", "chunks"):
        assert after[table] == renamed(start[table], EMPLOYEE, APPLICANT), table
        assert len(after[table]) == len(start[table])
    # The cases C-18 names, one by one.
    assert stored(corpus.documents["twice"]) == [APPLICANT, APPLICANT]
    assert stored(corpus.documents["both reversed"]) == [ADMINISTRATOR, APPLICANT]
    assert stored(corpus.documents["administrator"]) == [ADMINISTRATOR]
    assert stored(corpus.documents["nobody"]) == []
    assert stored(corpus.meetings["both"]) == [APPLICANT, ADMINISTRATOR]
    assert stored(corpus.meetings["administrator"]) == [ADMINISTRATOR]
    assert stored(corpus.chunks[("summary", "both")]) == [APPLICANT, ADMINISTRATOR]
    assert stored(corpus.chunks[("summary", "administrator")]) == [ADMINISTRATOR]
    assert stored(corpus.chunks[("orphan", "base")]) == [APPLICANT]
    assert stored(corpus.chunks[("orphan", "administrator")]) == [ADMINISTRATOR]
    for model in (Document, Meeting, ContentChunk):
        assert not model.objects.filter(visible_to_roles__contains=[EMPLOYEE]).exists()

    migrate_app_to(BEFORE)
    assert snapshot() == start

    migrate_app_to(THIS)
    assert snapshot() == after
    # Then the leaf, as the rest of the suite expects: since C-19 that is applications 0005, which
    # adds delete_own_documents to the renamed row, by its id, and changes nothing else here.
    migrate_app_to(applications_leaf())
    assert permission_codes(base.pk) == BASE_ROLE_CODES_AT_THE_LEAF
    assert {key: value for key, value in snapshot().items() if key != "role_permissions"} == {
        key: value for key, value in after.items() if key != "role_permissions"}


def test_a_description_someone_edited_is_left_as_it_is_both_ways(employee):
    """The other branch: the description is rewritten only where it still equals the text the step
    replaces, the seed's going forward and the new one going back."""
    migrate_app_to(BEFORE)
    Role.objects.filter(pk=employee.role_id).update(description=EDITED_DESCRIPTION)

    migrate_app_to(THIS)
    assert Role.objects.values_list("role_name", "description").get(pk=employee.role_id) == (
        APPLICANT, EDITED_DESCRIPTION)

    migrate_app_to(BEFORE)
    assert Role.objects.values_list("role_name", "description").get(pk=employee.role_id) == (
        EMPLOYEE, EDITED_DESCRIPTION)

    migrate_app_to(applications_leaf())  # the leaf again: since C-19, applications 0005


# --- Refusals, before any write, and the check after the writes ---------------------------------------


def _roles_lack_the_old_name(corpus, old, new):
    Role.objects.filter(role_name=old).update(role_name=SYNTHETIC_ROLE)
    return (f"roles holds 0 row(s) named {old!r} and 0 named {new!r}",
            lambda: Role.objects.filter(role_name=SYNTHETIC_ROLE).update(role_name=old))


def _roles_already_hold_the_new_name(corpus, old, new):
    extra = Role.objects.create(role_name=new, description="Synthetic")
    return f"roles holds 1 row(s) named {old!r} and 1 named {new!r}", extra.delete


def _a_document_already_carries_the_new_name(corpus, old, new):
    extra = make_document(corpus.uploader, title="Synthetic stray document", text=None, visible_to_roles=[new])
    corpus.documents["stray"] = extra
    return f"documents: 1 row(s) already carry {new!r} in visible_to_roles", extra.delete


def _a_meeting_already_carries_the_new_name(corpus, old, new):
    extra = make_meeting(title="Synthetic stray call", visible_to_roles=[ADMINISTRATOR, new])
    corpus.meetings["stray"] = extra
    return f"meetings: 1 row(s) already carry {new!r} in visible_to_roles", extra.delete


def _a_chunk_already_carries_the_new_name(corpus, old, new):
    extra = corpus._orphan([new])
    corpus.chunks[("orphan", "stray")] = extra
    return f"content_chunks: 1 row(s) already carry {new!r} in visible_to_roles", extra.delete


def _differs(chunk):
    """Change the chunk's own list, which carries no cascade, so it differs from its source's."""
    source_list = list(stored(chunk))
    ContentChunk.objects.filter(pk=chunk.pk).update(visible_to_roles=[ADMINISTRATOR, ADMINISTRATOR])
    return lambda: ContentChunk.objects.filter(pk=chunk.pk).update(visible_to_roles=source_list)


def _a_documents_chunk_differs_from_it(corpus, old, new):
    return ("content_chunks: 1 chunk(s) of documents carry a visible_to_roles that differs from their "
            "source's. Re-stamp them with apps.core.visibility.restamp_chunks, or rebuild them with "
            "manage.py reindex", _differs(corpus.chunks[("document", "both")]))


def _a_meetings_chunk_differs_from_it(corpus, old, new):
    return ("content_chunks: 1 chunk(s) of meetings carry a visible_to_roles that differs from their "
            "source's. Re-stamp them with apps.core.visibility.restamp_chunks, or rebuild them with "
            "manage.py reindex", _differs(corpus.chunks[("summary", "base")]))


REFUSALS = {
    "roles lack the old name": _roles_lack_the_old_name,
    "roles already hold the new name": _roles_already_hold_the_new_name,
    "a document already carries the new name": _a_document_already_carries_the_new_name,
    "a meeting already carries the new name": _a_meeting_already_carries_the_new_name,
    "a chunk already carries the new name": _a_chunk_already_carries_the_new_name,
    "a document's chunk differs from it": _a_documents_chunk_differs_from_it,
    "a meeting's chunk differs from it": _a_meetings_chunk_differs_from_it,
}
# Each refusal's opening words, to show that exactly one refusal fired.
REFUSAL_OPENINGS = ("roles holds ", "documents: ", "meetings: ", "content_chunks: ")


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("refusal", REFUSALS)
def test_each_refusal_stops_the_step_before_it_writes_anything(employee, administrator, refusal, direction):
    """C-18 conditions 1 and 3: each refusal, in each table, in each direction, refuses with nothing
    written and the migration not recorded, and its message gives counts, never a title, a text or an
    identifier. Once the condition is put right, the step runs."""
    old, new, start, target = stand_at(direction)
    corpus = Corpus(employee, old)
    expected, undo = REFUSALS[refusal](corpus, old, new)
    before, recorded = snapshot(), applied()

    with pytest.raises(rename.RoleRenameRefused) as refused:
        migrate_app_to(target)

    message = str(refused.value)
    assert message.startswith(f"Refused to rename the role {old!r} to {new!r}; nothing was written. ")
    assert expected in message
    assert sum(message.count(f" {opening}") for opening in REFUSAL_OPENINGS) == 1, message
    assert not [trace for trace in corpus.traces() if trace in message]
    assert (snapshot(), applied()) == (before, recorded)

    undo()
    migrate_app_to(target)
    assert (THIS in applied()) == (direction == FORWARD)
    migrate_app_to(applications_leaf())  # the leaf again: since C-19, applications 0005


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_a_failed_check_after_the_writes_rolls_them_back(employee, administrator, direction):
    """C-18 condition 2. A third role passes every refusal, since the old name is held and the new one
    is not, so the step writes; then ``roles`` does not hold exactly the new pair, and the check before
    commit takes every write back."""
    old, new, start, target = stand_at(direction)
    third = Role.objects.create(role_name=SYNTHETIC_ROLE, description="Synthetic")
    Corpus(employee, old)
    before, recorded = snapshot(), applied()

    with pytest.raises(rename.RoleRenameRefused) as failed:
        migrate_app_to(target)

    message = str(failed.value)
    assert message.startswith(f"The rename of the role {old!r} to {new!r} failed its checks and was rolled back. ")
    assert f"roles holds 3 row(s), not exactly {new!r} and {ADMINISTRATOR!r}." in message
    assert (snapshot(), applied()) == (before, recorded)

    third.delete()
    migrate_app_to(target)
    migrate_app_to(applications_leaf())  # the leaf again: since C-19, applications 0005


# --- Who reads what -----------------------------------------------------------------------------------


def readable_before(role_name):
    """What ``role_name`` read under the mapping as frozen before the rename: the FR-11 overlap."""
    effective = list(FROZEN_EFFECTIVE_ROLES[role_name])
    return {
        model.__name__: set(model.objects.filter(visible_to_roles__overlap=effective).values_list("pk", flat=True))
        for model in (Document, Meeting, ContentChunk)
    }


def readable_now(role_name):
    """What ``role_name`` reads through the live scoping functions."""
    return {
        "Document": set(scoped_documents(role_name=role_name).values_list("pk", flat=True)),
        "Meeting": set(scoped_meetings(role_name=role_name).values_list("pk", flat=True)),
        "ContentChunk": set(scoped_chunks(role_name=role_name).values_list("pk", flat=True)),
    }


def test_every_role_reads_exactly_the_rows_it_read_before(employee, administrator):
    migrate_app_to(BEFORE)
    corpus = Corpus(employee, EMPLOYEE)
    names_before = dict(Role.objects.values_list("pk", "role_name"))
    before = {pk: readable_before(name) for pk, name in names_before.items()}

    migrate_app_to(THIS)
    names_after = dict(Role.objects.values_list("pk", "role_name"))
    assert names_after == {employee.role_id: APPLICANT, administrator.role_id: ADMINISTRATOR}
    after = {pk: readable_now(names_after[pk]) for pk in names_before}

    assert after == before
    # Not vacuous: the base role reads its rows and none of the Administrator's, and the Administrator
    # reads both (D-66). Nobody reads the document marked for nobody.
    base, admin = after[employee.role_id], after[administrator.role_id]
    documents = corpus.documents
    assert base["Document"] == {documents[name].pk for name in ("base", "both", "both reversed", "twice")}
    assert admin["Document"] == base["Document"] | {documents["administrator"].pk}
    assert base["Meeting"] == {corpus.meetings["both"].pk, corpus.meetings["base"].pk}
    assert admin["Meeting"] == set(Meeting.objects.values_list("pk", flat=True))
    assert corpus.chunks[("orphan", "base")].pk in base["ContentChunk"]
    assert corpus.chunks[("summary", "administrator")].pk in admin["ContentChunk"] - base["ContentChunk"]
    assert corpus.chunks[("document", "nobody")].pk not in admin["ContentChunk"]


class CitingService:
    """A stub provider: every text embeds to QUERY, and the reply cites the first passage given."""

    def embed(self, texts, *, input_type=None):
        return EmbeddingResult(vectors=[list(QUERY) for _ in texts], model=STUB_EMBEDDING_MODEL,
                               dimension=settings.EMBEDDING_DIMENSION)

    def generate_statements(self, question, passages, **kwargs):
        return StatementList(statements=[Statement(text="A grounded statement.", chunk_id=passages[0].chunk_id)])

    def health(self):  # pragma: no cover - the answer path does not ask
        raise AssertionError("not called")


def test_each_session_lists_searches_and_asks_over_the_ids_its_role_read_before(
    session_client, employee, monkeypatch
):
    """End to end, from an Applicant session and an Administrator session: material written under the
    old name, renamed by the migration, and then listed, searched and asked about through the API. Each
    returns exactly the ids the role read before the rename."""
    migrate_app_to(BEFORE)
    Corpus(employee, EMPLOYEE, orphans=False)
    expected = readable_before(Role.objects.get(pk=session_client.user.role_id).role_name)
    migrate_app_to(THIS)
    assert Role.objects.get(pk=session_client.user.role_id).role_name == session_client.role_name
    client = session_client.client
    documents = {str(pk) for pk in expected["Document"]}
    meetings = {str(pk) for pk in expected["Meeting"]}
    chunks = {str(pk) for pk in expected["ContentChunk"]}
    assert documents and meetings and chunks

    listed = client.get("/api/documents")
    assert listed.status_code == 200
    assert {row["doc_id"] for row in listed.json()} == documents
    listed = client.get("/api/meetings")
    assert listed.status_code == 200
    assert {row["meeting_id"] for row in listed.json()} == meetings

    found = client.get("/api/search", {"q": SEARCH_TERM})
    assert found.status_code == 200
    assert {row["source_id"] for row in found.json()["documents"]["results"]} == documents
    assert {row["source_id"] for row in found.json()["meetings"]["results"]} == meetings

    monkeypatch.setattr(apps.ai, "get_ai_service", lambda: CitingService())
    answer = client.post("/api/ask", {"question": QUESTION}, format="json")
    assert answer.status_code == 200
    body = answer.json()
    assert body["answered"] is True
    assert {passage["chunk_id"] for source in body["sources"] for passage in source["passages"]} == chunks
    assert {source["source_id"] for source in body["sources"]} == documents | meetings
    assert body["result_count"] == len(chunks)


# --- After the rename, with the names as they are now -------------------------------------------------


UPLOAD_URL = "/api/documents"


def test_an_upload_naming_no_visibility_is_stamped_with_both_names_as_they_are_now(session_client, upload):
    response = session_client.client.post(
        UPLOAD_URL, {"file": upload("sample.txt"), "title": "Synthetic upload"}, format="multipart")

    assert response.status_code == 201, response.data
    assert response.data["visible_to_roles"] == [APPLICANT, ADMINISTRATOR]
    document = Document.objects.get(pk=response.data["doc_id"])
    assert document.visible_to_roles == [APPLICANT, ADMINISTRATOR]
    stamps = set(map(tuple, ContentChunk.objects.filter(source_id=document.pk).values_list(
        "visible_to_roles", flat=True)))
    assert stamps == {(APPLICANT, ADMINISTRATOR)}


def test_an_upload_whose_list_leaves_out_the_uploaders_own_role_is_still_refused(session_client, upload):
    """D-29, after the rename: an Applicant asking for ``["Administrator"]`` is refused with 403, and so
    is an Administrator asking for ``["Applicant"]``. Nothing is stored."""
    others = {APPLICANT: ADMINISTRATOR, ADMINISTRATOR: APPLICANT}
    response = session_client.client.post(
        UPLOAD_URL,
        {"file": upload("sample.txt"), "title": "Synthetic upload",
         "visible_to_roles": [others[session_client.role_name]]},
        format="multipart",
    )

    assert response.status_code == 403
    assert not Document.objects.exists()


def test_a_link_from_an_applicant_session_narrows_to_the_applicant_role_with_no_permission(
    employee, employee_client, administrator_client
):
    """C-15 after the rename: the Applicant role holds neither manage_documents nor manage_meetings and
    needs neither, since narrowing to it takes access from nobody (D-66). The Administrator still reads
    both."""
    assert not {MANAGE_DOCUMENTS_PERMISSION, MANAGE_MEETINGS_PERMISSION} & permission_codes(employee.role_id)
    document = make_document(employee, title="Synthetic resume", visible_to_roles=[APPLICANT, ADMINISTRATOR])
    meeting = make_meeting(title="Synthetic screen", visible_to_roles=[APPLICANT, ADMINISTRATOR])
    chunks = [Corpus._chunk(DOCUMENT_SOURCE_TYPE, document, 0), Corpus._chunk(MEETING_SOURCE_TYPE, meeting, 0),
              Corpus._chunk(MEETING_SOURCE_TYPE, meeting, 1, ai_generated=True)]
    application = make_application(employee)

    linked_document = employee_client.post(
        documents_url(application.pk), {"document": str(document.pk), "kind": "resume"}, format="json")
    linked_meeting = employee_client.post(
        meetings_url(application.pk), {"meeting": str(meeting.pk)}, format="json")

    assert (linked_document.status_code, linked_meeting.status_code) == (201, 201)
    assert stored(document) == stored(meeting) == [APPLICANT]
    assert [stored(chunk) for chunk in chunks] == [[APPLICANT]] * 3
    assert administrator_client.get(f"/api/documents/{document.pk}").status_code == 200
    assert administrator_client.get(f"/api/meetings/{meeting.pk}").status_code == 200
