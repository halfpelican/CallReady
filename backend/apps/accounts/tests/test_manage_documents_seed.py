"""Accounts migration 0005: ``manage_documents``, held by Administrator only (D-73).

FR-15's Server-End validation: "the requesting user must hold manage_documents to delete". This
is the seed ``DELETE /api/documents/{id}`` reads, after resolving the document through the
caller's scope (``apps/api/tests/test_document_delete.py`` tests that route from both roles).
Since CallReady's C-19 the route also reads ``delete_own_documents``, for the uploader, which
applications 0005 seeds (``apps/applications/tests/test_migration_0005_delete_own_documents.py``).
"""

import importlib

import pytest
from django.apps import apps as registry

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

pytestmark = pytest.mark.django_db

seed = importlib.import_module("apps.accounts.migrations.0005_seed_manage_documents")


def permission_names(role):
    return set(role.permissions.values_list("permission_name", flat=True))


def test_the_migration_uses_the_permission_constant():
    """The constant and the frozen migration name must agree, or the view would check a code
    nothing holds and refuse every delete, the Administrator's included."""
    assert seed.MANAGE_DOCUMENTS == MANAGE_DOCUMENTS_PERMISSION
    # Its role names are frozen: read as the roles are called today (frozen_role_names.py).
    assert by_todays_names(seed.ROLE_PERMISSIONS) == {
        ADMINISTRATOR_ROLE_NAME: (MANAGE_DOCUMENTS_PERMISSION,),
        APPLICANT_ROLE_NAME: (),
    }


def test_manage_documents_is_held_by_administrator_only(employee_role, administrator_role):
    assert Permission.objects.filter(permission_name=MANAGE_DOCUMENTS_PERMISSION).exists()
    assert MANAGE_DOCUMENTS_PERMISSION in permission_names(administrator_role)
    assert MANAGE_DOCUMENTS_PERMISSION not in permission_names(employee_role)


def test_the_seeded_permissions_are_exactly_the_nine_codes(employee_role, administrator_role):
    """Every seed so far, together: what each role holds after accounts 0003 to 0011 and
    applications 0005. Three codes until 0006 added ``manage_meetings`` (D-99), four until 0007
    added ``review_knowledge_gaps`` (D-107), five until 0008 added ``manage_tags`` (D-119
    finding 5), and six until 0010 added ``release_account_locks`` (FR-03, D-130), each
    Administrator's alone. Seven until 0011 added ``view_knowledge_map`` (FR-20, D-132),
    which the Applicant holds too, as it holds ``contribute_content``. Eight until CallReady's
    applications 0005 added ``delete_own_documents`` (C-19, S3-0d), held by both roles. (Named
    "exactly the eight codes" until then.)"""
    assert permission_names(administrator_role) == {
        MANAGE_ROLES_PERMISSION, CONTRIBUTE_CONTENT_PERMISSION, MANAGE_DOCUMENTS_PERMISSION,
        MANAGE_MEETINGS_PERMISSION, REVIEW_KNOWLEDGE_GAPS_PERMISSION, MANAGE_TAGS_PERMISSION,
        RELEASE_ACCOUNT_LOCKS_PERMISSION, VIEW_KNOWLEDGE_MAP_PERMISSION,
        DELETE_OWN_DOCUMENTS_PERMISSION,
    }
    assert permission_names(employee_role) == {
        CONTRIBUTE_CONTENT_PERMISSION, VIEW_KNOWLEDGE_MAP_PERMISSION, DELETE_OWN_DOCUMENTS_PERMISSION,
    }


def test_administrator_still_generalises_employee(employee_role, administrator_role):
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
    assert not Permission.objects.filter(permission_name=MANAGE_DOCUMENTS_PERMISSION).exists()
    # The rows cascade with the permission (D-12).
    assert not RolePermission.objects.filter(
        permission__permission_name=MANAGE_DOCUMENTS_PERMISSION
    ).exists()
    # 0003's, 0004's, 0006's, 0007's, 0008's, 0010's and 0011's seeds, and applications 0005's
    # (C-19), are untouched: unseeding one migration must not undo another. In particular the
    # uploader's delete_own_documents does not go with manage_documents.
    assert permission_names(administrator_role) == {
        MANAGE_ROLES_PERMISSION, CONTRIBUTE_CONTENT_PERMISSION, MANAGE_MEETINGS_PERMISSION,
        REVIEW_KNOWLEDGE_GAPS_PERMISSION, MANAGE_TAGS_PERMISSION, RELEASE_ACCOUNT_LOCKS_PERMISSION,
        VIEW_KNOWLEDGE_MAP_PERMISSION, DELETE_OWN_DOCUMENTS_PERMISSION,
    }
    assert permission_names(employee_role) == {
        CONTRIBUTE_CONTENT_PERMISSION, VIEW_KNOWLEDGE_MAP_PERMISSION, DELETE_OWN_DOCUMENTS_PERMISSION,
    }
    assert Role.objects.count() == 2  # the roles themselves are 0002's

    with frozen_role_rows():
        seed.seed_permissions(registry, None)
    assert MANAGE_DOCUMENTS_PERMISSION in permission_names(administrator_role)
    assert MANAGE_DOCUMENTS_PERMISSION not in permission_names(employee_role)
