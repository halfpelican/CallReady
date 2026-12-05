"""The role names an applied migration froze, and what those roles are called today (S3-0a).

An applied migration is never edited (CLAUDE.md section 7), so a migration that names a role keeps
the name it was written with: accounts 0002 seeds the roles under it, accounts 0003 to 0011 hold
their permissions against it, and documents 0011 and 0015 read ``visible_to_roles`` through frozen
copies of ``ROLE_NAMES`` and ``EFFECTIVE_ROLES``. A test that runs that frozen code has to hand it
rows that name the roles as the migration knew them, and a test that holds a frozen name equal to
``apps.core.constants`` has to read it as the role is called today. Both go through this module, so
a rename changes one place: ``RENAMED_SINCE_FROZEN``.

- ``todays_name(frozen)`` and ``by_todays_names(mapping)``: a frozen name, or a mapping keyed by
  frozen names, read as the roles are called today, for comparing with the constants.
- ``frozen_name(today)``: the name a frozen migration knows a role by, for a row that a test hands
  to frozen code called directly on the live database.
- ``frozen_role_rows()``: the live ``roles`` rows under their frozen names for the length of a
  ``with`` block, for a frozen seed called directly with the live registry, which looks each role
  up by name.
- ``stored_name(today)``: the name the ``roles`` table holds for a role at this moment, for a row a
  test writes while it moves the migration executor back and forth. A rename's own migration is
  reversed and applied again as the executor moves, and it carries a row across only if the row
  names the role as the table does at the time. So such a test never chooses a spelling itself.

What a test reads back from live data it asserts in today's names, through the constants, as every
other test does.

"Frozen" means frozen before the rename the map records. A migration written after a rename, such
as a later seed, freezes today's names; its tests call it as it is and use none of this, since
``frozen_role_rows()`` would hide from it the very names it looks up. ``applications
0005_seed_delete_own_documents`` (CallReady C-19) is one.

One role has been renamed since migrations froze its name: "Employee" became "Applicant" (C-18,
S3-0b), by ``applications 0004_rename_employee_to_applicant``. The map's one entry is read from that
migration's own ``RENAMED_FROM`` and ``RENAMED_TO``, so the two cannot disagree; a later rename adds
its entry the same way. Until S3-0b the map was empty and each function here was the identity.
apps/core/tests/test_role_spelling.py fails, naming this map, while a frozen migration names a role
that no role is called today.
"""

import importlib
from contextlib import contextmanager

_rename = importlib.import_module("apps.applications.migrations.0004_rename_employee_to_applicant")

# Frozen name -> today's name, for each role renamed since a migration froze its name.
RENAMED_SINCE_FROZEN: dict[str, str] = {_rename.RENAMED_FROM: _rename.RENAMED_TO}


def todays_name(frozen: str) -> str:
    """Today's name for the role a frozen migration calls ``frozen``."""
    return RENAMED_SINCE_FROZEN.get(frozen, frozen)


def frozen_name(today: str) -> str:
    """The name a frozen migration knows the role called ``today`` by."""
    for frozen, current in RENAMED_SINCE_FROZEN.items():
        if current == today:
            return frozen
    return today


def by_todays_names(mapping: dict) -> dict:
    """``mapping``, keyed by frozen role names, keyed by today's names instead."""
    return {todays_name(frozen): value for frozen, value in mapping.items()}


@contextmanager
def frozen_role_rows():
    """The live ``roles`` rows under their frozen names until the block ends, then under today's.

    A test calls a frozen migration's own functions inside this block and nothing else: within it,
    application code that looks a role up by today's name finds no row."""
    from apps.accounts.models import Role

    renamed = list(RENAMED_SINCE_FROZEN.items())
    for frozen, today in renamed:
        Role.objects.filter(role_name=today).update(role_name=frozen)
    try:
        yield
    finally:
        for frozen, today in renamed:
            Role.objects.filter(role_name=frozen).update(role_name=today)


def stored_name(today: str) -> str:
    """The name the ``roles`` table holds at this moment for the role called ``today``: today's name,
    or its frozen one while the database stands where a rename is not applied."""
    from apps.accounts.models import Role

    names = sorted(set(
        Role.objects.filter(role_name__in={today, frozen_name(today)}).values_list("role_name", flat=True)
    ))
    if len(names) != 1:
        raise LookupError(f"the roles table holds {names} for the role called {today!r} today")
    return names[0]
