"""applications 0004: the role "Employee" becomes "Applicant", in its ``roles`` row and in every
``visible_to_roles`` list (CallReady C-18, S3-0b). Written by hand; one reversible ``RunPython``.

``docs/decisions/2026-12-05-C-18-employee-becomes-applicant.md`` is the design, and
``security-reviewer`` passed it on five conditions. This migration is that design:

**Forward, in one transaction** (the migration is atomic, as Django makes it by default):

1. ``LOCK TABLE roles, documents, meetings, content_chunks IN SHARE ROW EXCLUSIVE MODE``. Readers carry
   on. A writer already in flight finishes before the lock is granted, and a new one waits until this
   commits, so no write interleaves with the migration's reads and writes. The lock does not protect
   against old code that read a source's list before this commits and writes chunks, or a new row,
   with the old name after it: that is why the server and both scheduled tasks are stopped while it
   runs (C-18 condition 4).
2. **Refuse, writing nothing**, if any of these holds (C-18 condition 1):
   - ``roles`` does not hold "Employee" without "Applicant";
   - any row of ``documents``, ``meetings`` or ``content_chunks`` already carries "Applicant". Nobody
     reads that name before the rename, so renaming would widen access to such a row: the one way
     this migration could;
   - any chunk whose source exists differs from its source's list, compared in order, for documents
     and for meetings. Renaming would carry an existing fault forward unseen. The fix is to re-stamp
     with ``apps.core.visibility.restamp_chunks`` or rebuild with ``manage.py reindex``.
   A refusal's message gives counts only: never a title, a text or an identifier.
3. Rename the ``roles`` row in place, keeping its id, so ``role_permissions`` and every user's
   ``role_id`` point at it as before.
4. Rewrite the row's description to "Can keep applications and add, search and ask about documents and
   calls", only where it still equals accounts 0002's text.
5. Replace the old name with the new, element by element, in ``visible_to_roles`` on ``documents``,
   ``meetings`` and ``content_chunks``, each filtered to rows that contain the old name. Summary passages
   are ``content_chunks`` rows, and so is a chunk whose source no longer exists, so both are renamed.
   ``array_replace`` keeps order and length, so a chunk equal to its source stays equal.
6. Check again before the transaction commits (C-18 condition 2): no row holds "Employee"; ``roles``
   holds exactly "Applicant" and "Administrator"; still no chunk whose source exists differs from its
   source's list. A failed check raises, and the transaction takes every write with it.

**Reverse:** the exact inverse, with the same refusals and checks and the names swapped (C-18
condition 3). The description goes back to accounts 0002's text only where it still equals the new
text.

**Casts, measured on PostgreSQL 16 on 5 December 2026, not assumed.** The three columns are
``character varying(32)[]``. ``array_replace(visible_to_roles, %s, %s)`` resolves with the values sent
untyped, as Django's client-side binding sends them, and with them typed ``text``; either way it
returns ``character varying[]``, which is written back into the column with no cast. ``%s =
ANY(visible_to_roles)`` needs none either. Only ``@>`` would: ``character varying[] @> text[]`` has no
operator, so it is not used here. So this migration needs no cast.

**Outside the cascade, by design.** Invariant 2's cascade runs through the models, and this migration
writes raw SQL, one of the routes ``apps/core/visibility.py`` names as outside it. That is why it
writes the chunks itself, with the same element-wise rule as the sources, and checks afterwards that
no chunk whose source exists differs from its source's list. It is the first write to
``visible_to_roles`` outside the cascade in application code or a migration; a test already writes a
chunk's list directly (``apps/core/visibility.py``).

**Frozen literals.** Every name here is written out, as the seed migrations' are, and nothing is
imported from ``apps.core.constants``, so the migration does what it did on the day it was written
whatever the constants later say. ``apps/core/tests/frozen_role_names.py`` reads ``RENAMED_FROM`` and
``RENAMED_TO`` from this module, so the tests' map of renamed roles and this migration cannot disagree.

**Dependencies.** ``applications 0003``, ``accounts 0013`` (the role name's choices, state only),
``documents 0015_departments`` and ``meetings 0002_visible_to_roles``. Documents 0011 and 0015 hold the
literal "Employee" in frozen code that reads ``visible_to_roles``. Depending on 0015 makes this run
after both on a fresh database, and makes any roll-back below 0015 reverse this first, so frozen code
never runs over renamed data. Meetings 0002 creates ``meetings.visible_to_roles``. The platform's
pinned migration order (``apps/core/tests/test_schema.py``) is unchanged apart from accounts 0013.

``apps/applications/tests/test_migration_0004_role_rename.py`` drives it both ways through the
migration executor.
"""

from django.db import migrations

# The rename, frozen (C-18). RENAMED_FROM is the name accounts 0002 seeded.
RENAMED_FROM = "Employee"
RENAMED_TO = "Applicant"
# The other role, which keeps its name. After either direction, roles holds exactly two rows.
KEPT = "Administrator"
# accounts 0002's description of the base role, and the one C-18 gives the renamed role.
DESCRIPTION_BEFORE = "Can view and search the knowledge base"
DESCRIPTION_AFTER = "Can keep applications and add, search and ask about documents and calls"

ROLES_TABLE = "roles"
CHUNKS_TABLE = "content_chunks"
# Each source table, its primary key, and the content_chunks.source_type its chunks carry.
SOURCE_TABLES = (
    ("documents", "doc_id", "document"),
    ("meetings", "meeting_id", "meeting"),
)
VISIBILITY_TABLES = ("documents", "meetings", CHUNKS_TABLE)
LOCK_STATEMENT = (
    "LOCK TABLE roles, documents, meetings, content_chunks IN SHARE ROW EXCLUSIVE MODE"
)


class RoleRenameRefused(RuntimeError):
    """The rename refused to start, or a check after its writes failed; nothing it wrote remains."""


def _count(cursor, sql, params=()):
    cursor.execute(sql, params)
    return cursor.fetchone()[0]


def _role_names(cursor):
    cursor.execute(f"SELECT role_name FROM {ROLES_TABLE} ORDER BY role_name")
    return [row[0] for row in cursor.fetchall()]


def _rows_carrying(cursor, name):
    """``{table: rows whose visible_to_roles contains name}``, for the three tables."""
    return {
        table: _count(cursor, f"SELECT count(*) FROM {table} WHERE %s = ANY(visible_to_roles)", [name])
        for table in VISIBILITY_TABLES
    }


def _chunks_differing_from_source(cursor):
    """``{source table: chunks whose source exists and whose list differs from it}``, compared in order.

    Array comparison in PostgreSQL is ordered, so ``[A, B]`` differs from ``[B, A]``, as
    ``restamp_chunks`` treats it. A chunk whose source does not exist is not counted."""
    return {
        table: _count(
            cursor,
            f"SELECT count(*) FROM {CHUNKS_TABLE} AS chunk JOIN {table} AS source "
            f"ON source.{key} = chunk.source_id "
            "WHERE chunk.source_type = %s "
            "AND chunk.visible_to_roles IS DISTINCT FROM source.visible_to_roles",
            [source_type],
        )
        for table, key, source_type in SOURCE_TABLES
    }


def _refusals(cursor, old, new):
    """What stops the rename from ``old`` to ``new`` before it writes anything: counts only."""
    found = []
    holding_old = _count(cursor, f"SELECT count(*) FROM {ROLES_TABLE} WHERE role_name = %s", [old])
    holding_new = _count(cursor, f"SELECT count(*) FROM {ROLES_TABLE} WHERE role_name = %s", [new])
    if holding_old != 1 or holding_new != 0:
        found.append(
            f"{ROLES_TABLE} holds {holding_old} row(s) named {old!r} and {holding_new} named {new!r}; "
            f"the rename needs one of the first and none of the second."
        )
    for table, rows in _rows_carrying(cursor, new).items():
        if rows:
            found.append(
                f"{table}: {rows} row(s) already carry {new!r} in visible_to_roles. No role reads that "
                f"name before the rename, so renaming would widen access to them; find where they came "
                f"from first."
            )
    for table, chunks in _chunks_differing_from_source(cursor).items():
        if chunks:
            found.append(
                f"{CHUNKS_TABLE}: {chunks} chunk(s) of {table} carry a visible_to_roles that differs "
                f"from their source's. Re-stamp them with apps.core.visibility.restamp_chunks, or "
                f"rebuild them with manage.py reindex, then migrate again."
            )
    return found


def _failed_checks(cursor, old, new):
    """What is wrong after the writes, before commit: counts and role names only."""
    found = []
    for table, rows in _rows_carrying(cursor, old).items():
        if rows:
            found.append(f"{table}: {rows} row(s) still carry {old!r} in visible_to_roles.")
    names = _role_names(cursor)
    if names != sorted([new, KEPT]):
        found.append(f"{ROLES_TABLE} holds {len(names)} row(s), not exactly {new!r} and {KEPT!r}.")
    for table, chunks in _chunks_differing_from_source(cursor).items():
        if chunks:
            found.append(
                f"{CHUNKS_TABLE}: {chunks} chunk(s) of {table} differ from their source after the rename."
            )
    return found


def _rename(schema_editor, *, old, new, description_before, description_after):
    """Rename the role ``old`` to ``new`` everywhere it is stored, or raise having written nothing."""
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(LOCK_STATEMENT)
        refusals = _refusals(cursor, old, new)
        if refusals:
            raise RoleRenameRefused(
                f"Refused to rename the role {old!r} to {new!r}; nothing was written. "
                + " ".join(refusals)
            )
        cursor.execute(
            f"UPDATE {ROLES_TABLE} SET role_name = %s WHERE role_name = %s", [new, old]
        )
        cursor.execute(
            f"UPDATE {ROLES_TABLE} SET description = %s WHERE role_name = %s AND description = %s",
            [description_after, new, description_before],
        )
        for table in VISIBILITY_TABLES:
            cursor.execute(
                f"UPDATE {table} SET visible_to_roles = array_replace(visible_to_roles, %s, %s) "
                "WHERE %s = ANY(visible_to_roles)",
                [old, new, old],
            )
        failed = _failed_checks(cursor, old, new)
        if failed:
            raise RoleRenameRefused(
                f"The rename of the role {old!r} to {new!r} failed its checks and was rolled back. "
                + " ".join(failed)
            )


def rename_forward(apps, schema_editor):
    _rename(
        schema_editor,
        old=RENAMED_FROM,
        new=RENAMED_TO,
        description_before=DESCRIPTION_BEFORE,
        description_after=DESCRIPTION_AFTER,
    )


def rename_backward(apps, schema_editor):
    _rename(
        schema_editor,
        old=RENAMED_TO,
        new=RENAMED_FROM,
        description_before=DESCRIPTION_AFTER,
        description_after=DESCRIPTION_BEFORE,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0003_device_tokens"),
        ("accounts", "0013_role_name_choices"),
        ("documents", "0015_departments"),
        ("meetings", "0002_visible_to_roles"),
    ]

    operations = [
        migrations.RunPython(rename_forward, rename_backward),
    ]
