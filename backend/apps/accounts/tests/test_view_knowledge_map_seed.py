"""Accounts migration 0011: ``view_knowledge_map``, held by both roles (D-132).

FR-20's knowledge map, ``GET /api/knowledge-map``, checks this code before anything else on the
request. The proposal names no permission for FR-20; the lead decided on 14 November 2026 that
the route sits behind a code of its own, held by Employee and Administrator. Seeded the way 0004
seeds ``contribute_content`` (D-30): both roles hold it, so in the shipped seed it refuses nobody,
and the test that proves the gate works takes it away from a role and asserts the 403
(``apps/api/tests/test_knowledge_map.py``, from both roles).

The reversal is tested two ways, as 0006's to 0008's are: through the migration's own functions,
and through the migration executor, migrating ``accounts`` back to 0010 and forward again.

**The number and the dependency.** 0009 and 0010 are FR-03's (D-130). This migration was written
while they were on FR-03's branch, and depended on 0008 as 0009 did. FR-03 reached ``main`` first,
so the dependency was re-pointed to 0010 in the merge of 15 November 2026, before this migration
had been pushed or applied anywhere (D-132's dated note). ``accounts`` has one leaf, and the
executor test below says so. It was 0011 until the merge of 17 November 2026, which re-pointed
accounts 0012 (D-137, ``users.picture``) onto 0011, so the test asks that 0011 is on the path to
the leaf rather than the leaf.
"""

import importlib

import pytest
from django.apps import apps as registry
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.accounts.models import Permission, Role, RolePermission
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    CONTRIBUTE_CONTENT_PERMISSION,
    DELETE_OWN_DOCUMENTS_PERMISSION,
    MANAGE_DOCUMENTS_PERMISSION,
    MANAGE_MEETINGS_PERMISSION,
    MANAGE_ROLES_PERMISSION,
    MANAGE_TAGS_PERMISSION,
    RELEASE_ACCOUNT_LOCKS_PERMISSION,
    REVIEW_KNOWLEDGE_GAPS_PERMISSION,
    VIEW_KNOWLEDGE_MAP_PERMISSION,
)
from apps.core.tests.frozen_role_names import by_todays_names, frozen_role_rows
from apps.core.tests.migration_executor import migrate_app_to as migrate_accounts_to

pytestmark = pytest.mark.django_db

seed = importlib.import_module("apps.accounts.migrations.0011_seed_view_knowledge_map")

THIS_MIGRATION = ("accounts", "0011_seed_view_knowledge_map")
PREVIOUS_MIGRATION = ("accounts", "0010_seed_release_account_locks")
EARLIER_ADMINISTRATOR_CODES = {
    MANAGE_ROLES_PERMISSION, CONTRIBUTE_CONTENT_PERMISSION, MANAGE_DOCUMENTS_PERMISSION,
    MANAGE_MEETINGS_PERMISSION, REVIEW_KNOWLEDGE_GAPS_PERMISSION, MANAGE_TAGS_PERMISSION,
    RELEASE_ACCOUNT_LOCKS_PERMISSION,
}
EARLIER_EMPLOYEE_CODES = {CONTRIBUTE_CONTENT_PERMISSION}
# CallReady's applications 0005 (C-19) seeds delete_own_documents for both roles after this
# migration, so unseeding 0011's own code alone leaves it in place on both. Migrating accounts back
# to 0010 reverses applications 0005 too, so it is not among what is left then.
LATER_CODES = {DELETE_OWN_DOCUMENTS_PERMISSION}


def permission_names(role):
    return set(role.permissions.values_list("permission_name", flat=True))


def test_the_migration_uses_the_permission_constant():
    """The constant and the frozen migration name must agree, or the route would check a code
    nothing holds and refuse everybody."""
    assert seed.VIEW_KNOWLEDGE_MAP == VIEW_KNOWLEDGE_MAP_PERMISSION
    # Its role names are frozen: read as the roles are called today (frozen_role_names.py).
    assert by_todays_names(seed.ROLE_PERMISSIONS) == {
        ADMINISTRATOR_ROLE_NAME: (VIEW_KNOWLEDGE_MAP_PERMISSION,),
        APPLICANT_ROLE_NAME: (VIEW_KNOWLEDGE_MAP_PERMISSION,),
    }


def test_the_migration_depends_on_0010_and_nothing_else():
    """It builds on the last accounts migration ``main`` holds, FR-03's 0010 (D-130). A dependency
    on 0008, which it had before the merge of 15 November 2026, would give ``accounts`` two leaves."""
    assert seed.Migration.dependencies == [PREVIOUS_MIGRATION]


def test_it_is_a_new_code_and_not_one_already_seeded():
    """D-132: a code of its own, so that granting or revoking it changes nothing else."""
    assert VIEW_KNOWLEDGE_MAP_PERMISSION not in EARLIER_ADMINISTRATOR_CODES
    assert Permission.objects.filter(permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION).count() == 1


def test_both_roles_may_view_the_knowledge_map(employee_role, administrator_role):
    assert Permission.objects.filter(permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION).exists()
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(employee_role)
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(administrator_role)
    holders = set(
        Role.objects.filter(permissions__permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION)
        .values_list("role_name", flat=True)
    )
    assert holders == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}


def test_administrator_still_generalises_employee(employee_role, administrator_role):
    # FR-05's "Administrator generalises Employee": a code the Applicant holds, the Administrator
    # holds too.
    assert permission_names(administrator_role) >= permission_names(employee_role)


def test_seed_is_idempotent():
    before = (Permission.objects.count(), RolePermission.objects.count())
    # The frozen seed runs on the roles rows under its frozen names (frozen_role_names.py).
    with frozen_role_rows():
        seed.seed_permissions(registry, None)
    assert (Permission.objects.count(), RolePermission.objects.count()) == before


def test_seed_is_reversible(employee_role, administrator_role):
    with frozen_role_rows():
        seed.unseed_permissions(registry, None)
    assert not Permission.objects.filter(permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION).exists()
    # The rows cascade with the permission (D-12), for both roles.
    assert not RolePermission.objects.filter(
        permission__permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION
    ).exists()
    # 0003's to 0010's seeds, and applications 0005's, are untouched: unseeding one migration must
    # not undo another.
    assert permission_names(administrator_role) == EARLIER_ADMINISTRATOR_CODES | LATER_CODES
    assert permission_names(employee_role) == EARLIER_EMPLOYEE_CODES | LATER_CODES
    assert Role.objects.count() == 2  # the roles themselves are 0002's

    with frozen_role_rows():
        seed.seed_permissions(registry, None)
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(administrator_role)
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(employee_role)


def test_the_migration_reverses_through_the_executor(employee_role, administrator_role):
    """Migrating ``accounts`` back to 0010 runs ``unseed_permissions`` as Django would, and forward
    again, to the leaf, restores the seed for both roles. This also proves ``accounts`` has one
    leaf: a second leaf stops ``migrate`` and ``makemigrations --check``, which are CI's two steps
    before the suite.

    0011 was that leaf until accounts 0012 (D-137, ``users.picture``) was re-pointed onto it in the
    merge of 17 November 2026. The test now checks that 0011 is on the path to the leaf rather than
    the leaf, so a later migration does not break this test, as the earlier seeds' tests do, and
    migrates forward to the leaf, which reapplies 0012 and, since C-18, 0013 too, with applications
    0004, the role's rename, which depends on 0013, and since C-19 applications 0005, which depends
    on the rename. Going back to 0010 unapplies applications 0005, the rename, 0013 and 0012 as
    well, since each depends on the one before it, so both roles are left with the earlier codes
    alone; the roles row is called "Employee" until the test returns to the leaf, and every check
    here reads it by primary key."""
    graph = MigrationExecutor(connection).loader.graph
    leaves = [key for key in graph.leaf_nodes() if key[0] == "accounts"]
    assert len(leaves) == 1, leaves
    [leaf] = leaves
    plan = graph.forwards_plan(leaf)
    assert plan.index(PREVIOUS_MIGRATION) < plan.index(THIS_MIGRATION) < plan.index(leaf)

    migrate_accounts_to(PREVIOUS_MIGRATION)
    assert not Permission.objects.filter(permission_name=VIEW_KNOWLEDGE_MAP_PERMISSION).exists()
    assert permission_names(administrator_role) == EARLIER_ADMINISTRATOR_CODES
    assert permission_names(employee_role) == EARLIER_EMPLOYEE_CODES

    migrate_accounts_to(leaf)
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(administrator_role)
    assert VIEW_KNOWLEDGE_MAP_PERMISSION in permission_names(employee_role)
