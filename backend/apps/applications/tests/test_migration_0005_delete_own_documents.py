"""applications 0005: ``delete_own_documents``, held by Applicant and Administrator (CallReady C-19,
S3-0d).

The seed ``DELETE /api/documents/{id}`` and the detail's ``can_delete`` read, beside
``manage_documents``, for a document the caller uploaded (``apps/api/tests/test_document_delete.py``
and ``test_document_detail_fields.py`` test both from both roles). C-19's "The build's conditions"
make it a migration of its own in ``applications``, depending on the rename, ``applications 0004``,
with frozen role names, idempotent, and reversed by deleting the permission. What this file proves:

- the frozen code and names agree with the constants, and the migration imports nothing but Django's
  migrations module;
- both roles hold the code, and only they; Administrator still generalises Applicant; and
  ``manage_documents`` is still the Administrator's alone;
- the seed is idempotent and reversible through its own functions, called directly, never inside
  ``frozen_role_rows()``, since it was written after the rename and names the roles as they are now
  (``apps/core/tests/frozen_role_names.py``);
- through the migration executor, both ways, and from below the rename;
- its place in the plan: one dependency, the rename; on a clean start it runs after the rename and
  everything the rename needs; and every move that reverses the rename reverses it first.
"""

import ast
import importlib

import pytest
from django.apps import apps as registry
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder

from apps.accounts.models import Permission, Role, RolePermission
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    CONTRIBUTE_CONTENT_PERMISSION,
    DELETE_OWN_DOCUMENTS_PERMISSION,
    MANAGE_DOCUMENTS_PERMISSION,
    VIEW_KNOWLEDGE_MAP_PERMISSION,
)
from apps.core.tests.frozen_role_names import frozen_name
from apps.core.tests.migration_executor import migrate_app_to

pytestmark = pytest.mark.django_db

seed = importlib.import_module("apps.applications.migrations.0005_seed_delete_own_documents")

THIS = ("applications", "0005_seed_delete_own_documents")
RENAME = ("applications", "0004_rename_employee_to_applicant")


def permission_names(role):
    return set(role.permissions.values_list("permission_name", flat=True))


def holders_of(code):
    return set(Role.objects.filter(permissions__permission_name=code).values_list("role_name", flat=True))


def applied():
    return set(MigrationRecorder(connection).applied_migrations())


def test_the_migration_uses_the_permission_constant_and_todays_role_names():
    """The constant and the frozen code must agree, or the delete route would check a code nothing
    holds and refuse every uploader. The role names are today's, written out: the seed was written
    after the rename (C-18), so they are compared with the constants directly, not through
    ``by_todays_names``."""
    assert seed.DELETE_OWN_DOCUMENTS == DELETE_OWN_DOCUMENTS_PERMISSION
    assert seed.ROLE_PERMISSIONS == {
        APPLICANT_ROLE_NAME: (DELETE_OWN_DOCUMENTS_PERMISSION,),
        ADMINISTRATOR_ROLE_NAME: (DELETE_OWN_DOCUMENTS_PERMISSION,),
    }
    # Frozen, as the accounts seeds are: nothing but Django's migrations module is imported.
    tree = ast.parse(open(seed.__file__, encoding="utf-8").read())
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert imported == {"django.db"}


def test_it_is_a_new_code_and_not_manage_documents():
    """A code of its own (C-19 item 1), so withholding it from a role, or granting it, changes
    nothing else."""
    assert DELETE_OWN_DOCUMENTS_PERMISSION != MANAGE_DOCUMENTS_PERMISSION
    assert Permission.objects.filter(permission_name=DELETE_OWN_DOCUMENTS_PERMISSION).count() == 1


def test_both_roles_hold_it_and_manage_documents_stays_the_administrators(employee_role, administrator_role):
    assert DELETE_OWN_DOCUMENTS_PERMISSION in permission_names(employee_role)
    assert DELETE_OWN_DOCUMENTS_PERMISSION in permission_names(administrator_role)
    assert holders_of(DELETE_OWN_DOCUMENTS_PERMISSION) == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}
    assert holders_of(MANAGE_DOCUMENTS_PERMISSION) == {ADMINISTRATOR_ROLE_NAME}


def test_administrator_still_generalises_employee(employee_role, administrator_role):
    assert permission_names(administrator_role) >= permission_names(employee_role)


def test_seed_is_idempotent():
    before = (Permission.objects.count(), RolePermission.objects.count())
    # Called directly, with today's roles rows: no frozen_role_rows(), which would rename "Applicant"
    # back to "Employee" and leave this seed nothing to find.
    seed.seed_permissions(registry, None)
    seed.seed_permissions(registry, None)
    assert (Permission.objects.count(), RolePermission.objects.count()) == before
    assert holders_of(DELETE_OWN_DOCUMENTS_PERMISSION) == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}


def test_seed_is_reversible(employee_role, administrator_role):
    administrator_before = permission_names(administrator_role)
    employee_before = permission_names(employee_role)

    seed.unseed_permissions(registry, None)

    assert not Permission.objects.filter(permission_name=DELETE_OWN_DOCUMENTS_PERMISSION).exists()
    # The rows cascade with the permission (D-12), for both roles.
    assert not RolePermission.objects.filter(
        permission__permission_name=DELETE_OWN_DOCUMENTS_PERMISSION
    ).exists()
    # Every other seed's codes are untouched: unseeding one migration must not undo another.
    assert permission_names(administrator_role) == administrator_before - {DELETE_OWN_DOCUMENTS_PERMISSION}
    assert permission_names(employee_role) == employee_before - {DELETE_OWN_DOCUMENTS_PERMISSION}
    assert permission_names(employee_role) == {CONTRIBUTE_CONTENT_PERMISSION, VIEW_KNOWLEDGE_MAP_PERMISSION}
    assert Role.objects.count() == 2  # the roles themselves are accounts 0002's

    seed.seed_permissions(registry, None)
    assert holders_of(DELETE_OWN_DOCUMENTS_PERMISSION) == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}


def test_the_seed_reverses_and_applies_through_the_executor(employee_role, administrator_role):
    """Migrating ``applications`` back to the rename runs ``unseed_permissions`` as Django would, and
    the rename stays applied; forward to the leaf restores the seed for both roles, on the same role
    rows."""
    administrator_before = permission_names(administrator_role)

    migrate_app_to(RENAME)
    assert THIS not in applied() and RENAME in applied()
    assert not Permission.objects.filter(permission_name=DELETE_OWN_DOCUMENTS_PERMISSION).exists()
    assert Role.objects.get(pk=employee_role.pk).role_name == APPLICANT_ROLE_NAME
    assert permission_names(administrator_role) == administrator_before - {DELETE_OWN_DOCUMENTS_PERMISSION}

    migrate_app_to(THIS)
    assert THIS in applied()
    assert holders_of(DELETE_OWN_DOCUMENTS_PERMISSION) == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}
    assert permission_names(administrator_role) == administrator_before


@pytest.mark.parametrize("below", [("applications", "0003_device_tokens"), ("accounts", "0012_user_picture"),
                                   ("documents", "0014_merge_fr16_and_d128")],
                         ids=["applications", "accounts", "documents"])
def test_a_move_that_reverses_the_rename_reverses_the_seed_first_and_the_leaf_applies_both(
    employee_role, below
):
    """C-19, "The build's conditions": the seed names "Applicant", which exists only while the rename
    is applied. Every move that reverses the rename reverses the seed first; back at the leaf, the
    rename runs and then the seed, which finds the role under today's name."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # documents 0015 and 0016 alter tables
    graph = MigrationExecutor(connection).loader.graph
    leaf = next(node for node in graph.leaf_nodes() if node[0] == below[0])

    migrate_app_to(below)
    assert not {THIS, RENAME} & applied()
    assert not Permission.objects.filter(permission_name=DELETE_OWN_DOCUMENTS_PERMISSION).exists()
    # The rename, reversed: the row carries the name the frozen migrations knew it by.
    assert Role.objects.get(pk=employee_role.pk).role_name == frozen_name(APPLICANT_ROLE_NAME)

    migrate_app_to(leaf)
    assert {THIS, RENAME} <= applied()
    assert holders_of(DELETE_OWN_DOCUMENTS_PERMISSION) == {APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME}


def test_its_place_in_the_plan():
    """One dependency, the rename. On a clean start it runs right after the rename, and so after the
    role seed and everything the rename needs; an ``accounts`` migration depending on ``accounts 0013``
    alone would have run before the rename, which is why it is not one. It is the leaf of
    ``applications``, and each move that reverses the rename reverses it first."""
    executor = MigrationExecutor(connection)
    graph = executor.loader.graph
    assert graph.nodes[THIS].dependencies == [RENAME]
    assert THIS in graph.leaf_nodes()
    plan = [(migration.app_label, migration.name)
            for migration, _ in executor.migration_plan(graph.leaf_nodes(), clean_start=True)]
    assert plan.index(THIS) == plan.index(RENAME) + 1
    for earlier in (("accounts", "0002_seed_roles"), ("accounts", "0013_role_name_choices"),
                    ("documents", "0015_departments"), ("meetings", "0002_visible_to_roles")):
        assert plan.index(earlier) < plan.index(RENAME) < plan.index(THIS), earlier
    for reversing_the_rename in (RENAME, ("accounts", "0013_role_name_choices"),
                                 ("documents", "0015_departments"), ("meetings", "0002_visible_to_roles")):
        backwards = graph.backwards_plan(reversing_the_rename)
        assert backwards.index(THIS) < backwards.index(RENAME), reversing_the_rename
