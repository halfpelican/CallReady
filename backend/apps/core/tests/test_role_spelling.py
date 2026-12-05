"""The two maps that keep the suite from depending on how a role's name is spelled (S3-0a).

- ``ROLE_FIXTURES`` in the root conftest.py names the fixture that supplies each role's user, so no
  fixture name or test id is built from a role's name. A wrong entry would give one role's session
  the other role's name, and every dual-role test would believe the label.
- ``RENAMED_SINCE_FROZEN`` in apps/core/tests/frozen_role_names.py says what each role a frozen
  migration names is called today. Left stale by a rename, it would fail the seed and backfill tests
  one by one, each for a reason that looks like its own. The test below says so once, naming the map.

The map holds one rename, "Employee" to "Applicant" (C-18, S3-0b), read from the migration that
performs it; a test below holds the two equal. The last three tests replace the map with a synthetic
entry, so that what a rename relies on is shown working on a name no migration uses, failure paths
included.
"""

import importlib

import pytest
from django.db.migrations.loader import MigrationLoader
from django.urls import reverse

from apps.accounts.models import Role
from apps.core.constants import ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME, ROLE_NAMES
from apps.core.tests import frozen_role_names
from apps.core.tests.frozen_role_names import (
    by_todays_names,
    frozen_name,
    frozen_role_rows,
    stored_name,
    todays_name,
)
from conftest import ROLE_FIXTURES, ROLE_IDS

ME = reverse("auth-me")

# Each applied migration known to freeze role names, so that the search below cannot pass by
# finding none.
KNOWN_FROZEN = {
    "apps.accounts.migrations.0002_seed_roles",
    "apps.accounts.migrations.0003_seed_permissions",
    "apps.accounts.migrations.0004_seed_contribute_content",
    "apps.accounts.migrations.0005_seed_manage_documents",
    "apps.accounts.migrations.0006_seed_manage_meetings",
    "apps.accounts.migrations.0007_seed_review_knowledge_gaps",
    "apps.accounts.migrations.0008_seed_manage_tags",
    "apps.accounts.migrations.0010_seed_release_account_locks",
    "apps.accounts.migrations.0011_seed_view_knowledge_map",
    "apps.documents.migrations.0011_grown_marks_withheld_tags",
    "apps.documents.migrations.0015_departments",
    # CallReady's C-19 (S3-0d): the delete_own_documents seed. Written after the rename, so it
    # freezes today's names, which the map leaves as they are.
    "apps.applications.migrations.0005_seed_delete_own_documents",
}
# Fits roles.role_name's 32 characters, and no role is called it.
SYNTHETIC_FROZEN_NAME = "Synthetic frozen role name"


# --- ROLE_FIXTURES ---------------------------------------------------------------------------------


def test_every_role_has_a_fixture_and_the_ids_keep_the_fixture_names():
    """Benjamin's ruling of 5 December 2026 keeps the fixture names. The ids of the tests
    parametrised over the roles are those names, so a test that backend/docs/decisions.md cites as
    ``[employee]`` keeps that id whatever the role is called."""
    assert set(ROLE_FIXTURES) == set(ROLE_NAMES)
    assert ROLE_IDS == ["employee", "administrator"]


@pytest.mark.django_db
@pytest.mark.parametrize("role_name", ROLE_NAMES, ids=ROLE_IDS)
def test_the_fixture_listed_for_each_role_supplies_a_user_who_holds_it(request, role_name):
    user = request.getfixturevalue(ROLE_FIXTURES[role_name])
    assert user.role.role_name == role_name


@pytest.mark.django_db
def test_each_session_is_the_role_it_is_labelled_with_as_the_server_resolves_it(session_client):
    response = session_client.client.get(ME)
    assert response.status_code == 200
    assert response.json()["role"] == session_client.role_name == session_client.user.role.role_name


# --- RENAMED_SINCE_FROZEN --------------------------------------------------------------------------


def frozen_migration_modules() -> dict:
    """``{module name: role names it freezes}`` for every migration of this project's apps that
    holds a module-level role vocabulary, as the seeds and documents 0011 and 0015 do."""
    found = {}
    for migration in MigrationLoader(None, ignore_no_migrations=True).disk_migrations.values():
        name = type(migration).__module__
        if not name.startswith("apps."):
            continue
        module = importlib.import_module(name)
        # accounts 0002's ROLES holds (name, description) pairs.
        names = {row[0] if isinstance(row, tuple) else row for row in getattr(module, "ROLES", ())}
        names |= set(getattr(module, "ROLE_PERMISSIONS", {}))
        names |= set(getattr(module, "ROLE_NAMES", ()))
        for role, effective in getattr(module, "EFFECTIVE_ROLES", {}).items():
            names |= {role, *effective}
        if names:
            found[name] = names
    return found


def test_the_map_records_the_rename_its_migration_performs():
    """The one entry is the rename applications 0004 performs, from a name accounts 0002 seeded to a
    name a role holds today, so a test that hands frozen code the old name hands it a real one."""
    rename = importlib.import_module("apps.applications.migrations.0004_rename_employee_to_applicant")
    seed = importlib.import_module("apps.accounts.migrations.0002_seed_roles")
    assert frozen_role_names.RENAMED_SINCE_FROZEN == {rename.RENAMED_FROM: rename.RENAMED_TO}
    assert rename.RENAMED_FROM in {name for name, _ in seed.ROLES}
    assert rename.RENAMED_FROM not in ROLE_NAMES
    assert rename.RENAMED_TO in ROLE_NAMES


def test_every_role_a_frozen_migration_names_is_called_something_today():
    found = frozen_migration_modules()
    assert KNOWN_FROZEN <= set(found), sorted(KNOWN_FROZEN - set(found))
    assert set(frozen_role_names.RENAMED_SINCE_FROZEN.values()) <= set(ROLE_NAMES)
    for module_name, names in sorted(found.items()):
        stale = sorted(name for name in names if todays_name(name) not in ROLE_NAMES)
        assert not stale, (
            f"{module_name} names {stale}, and no role is called that today. RENAMED_SINCE_FROZEN in "
            "apps/core/tests/frozen_role_names.py must say what each is called now."
        )


@pytest.mark.django_db
def test_under_a_rename_the_names_translate_and_the_rows_are_renamed_only_inside_the_block(
    monkeypatch, employee_role, administrator_role
):
    monkeypatch.setattr(frozen_role_names, "RENAMED_SINCE_FROZEN", {SYNTHETIC_FROZEN_NAME: APPLICANT_ROLE_NAME})
    assert (frozen_name(APPLICANT_ROLE_NAME), todays_name(SYNTHETIC_FROZEN_NAME)) == (
        SYNTHETIC_FROZEN_NAME, APPLICANT_ROLE_NAME)
    assert frozen_name(ADMINISTRATOR_ROLE_NAME) == todays_name(ADMINISTRATOR_ROLE_NAME) == ADMINISTRATOR_ROLE_NAME
    assert by_todays_names({SYNTHETIC_FROZEN_NAME: "a", ADMINISTRATOR_ROLE_NAME: "b"}) == {
        APPLICANT_ROLE_NAME: "a", ADMINISTRATOR_ROLE_NAME: "b"}

    def names():
        return dict(Role.objects.values_list("pk", "role_name"))

    # stored_name follows the table: the frozen name while the rows hold it, today's after.
    with frozen_role_rows():
        assert names() == {employee_role.pk: SYNTHETIC_FROZEN_NAME, administrator_role.pk: ADMINISTRATOR_ROLE_NAME}
        assert stored_name(APPLICANT_ROLE_NAME) == SYNTHETIC_FROZEN_NAME
        assert stored_name(ADMINISTRATOR_ROLE_NAME) == ADMINISTRATOR_ROLE_NAME
    assert names() == {employee_role.pk: APPLICANT_ROLE_NAME, administrator_role.pk: ADMINISTRATOR_ROLE_NAME}
    assert stored_name(APPLICANT_ROLE_NAME) == APPLICANT_ROLE_NAME


@pytest.mark.django_db
def test_the_rows_get_todays_names_back_when_the_block_raises(monkeypatch, employee_role):
    monkeypatch.setattr(frozen_role_names, "RENAMED_SINCE_FROZEN", {SYNTHETIC_FROZEN_NAME: APPLICANT_ROLE_NAME})

    with pytest.raises(LookupError), frozen_role_rows():
        assert Role.objects.get(pk=employee_role.pk).role_name == SYNTHETIC_FROZEN_NAME
        raise LookupError("a frozen seed failing inside the block")

    assert Role.objects.get(pk=employee_role.pk).role_name == APPLICANT_ROLE_NAME


@pytest.mark.django_db
def test_stored_name_refuses_to_choose_when_the_table_holds_both_names(monkeypatch, employee_role):
    """Both names at once is a database neither side of a rename leaves, so no spelling is right."""
    monkeypatch.setattr(frozen_role_names, "RENAMED_SINCE_FROZEN", {SYNTHETIC_FROZEN_NAME: APPLICANT_ROLE_NAME})
    Role.objects.create(role_name=SYNTHETIC_FROZEN_NAME, description="Synthetic")

    with pytest.raises(LookupError):
        stored_name(APPLICANT_ROLE_NAME)
