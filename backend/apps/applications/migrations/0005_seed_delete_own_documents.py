"""applications 0005: seed ``delete_own_documents``, held by Applicant and Administrator (CallReady
C-19, S3-0d). Written by hand; one reversible ``RunPython``.

``docs/decisions/2026-12-05-C-19-applicant-account-and-own-uploads.md`` is the design, approved by
Benjamin on 5 December 2026. A document's uploader may delete it where the uploader's role holds
this code: ``DELETE /api/documents/{id}`` and the detail's ``can_delete`` allow a caller whose role
holds ``manage_documents``, or holds this code and uploaded the document, after the scope's 404
(D-73's order). ``may_delete_document`` in ``apps/api/permissions.py`` is that check.

**Why it is an ``applications`` migration that depends on ``applications 0004``** (C-19, "The
build's conditions"). It names the role "Applicant", which exists only once ``applications 0004``
has renamed "Employee". An ``accounts`` migration depending only on ``accounts 0013`` would run
before the rename on a fresh database and fail to find the role. It is not part of the rename's
migration either, which changes no behaviour. As its own node it can be reversed alone
(``migrate applications 0004``) without reversing the rename. The other way round is not possible:
it names "Applicant", so it depends on the rename, and every move that reverses the rename reverses
this first and takes the permission away with it.

**Frozen literals**, as the accounts seeds freeze theirs: the two role names and the code are
written out, and nothing is imported from ``apps.core.constants``, so the migration does what it
did on the day it was written whatever the constants later say. It was written after the rename,
so it freezes today's names; its tests call it directly and never inside ``frozen_role_rows()``
(``apps/core/tests/frozen_role_names.py``). A test asserts ``DELETE_OWN_DOCUMENTS_PERMISSION``
agrees.

**Idempotent**, by ``get_or_create``, and **reversible** by deleting the permission: its
``role_permissions`` rows cascade with it (D-12), whichever roles hold it by then. Administrator's
permission set stays a superset of Applicant's, which is what "Administrator generalises
Applicant" means here.
"""

from django.db import migrations

DELETE_OWN_DOCUMENTS = "delete_own_documents"

ROLE_PERMISSIONS = {
    "Applicant": (DELETE_OWN_DOCUMENTS,),
    "Administrator": (DELETE_OWN_DOCUMENTS,),
}


def seed_permissions(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    Permission = apps.get_model("accounts", "Permission")
    RolePermission = apps.get_model("accounts", "RolePermission")
    for role_name, permission_names in ROLE_PERMISSIONS.items():
        role = Role.objects.get(role_name=role_name)
        for permission_name in permission_names:
            permission, _ = Permission.objects.get_or_create(permission_name=permission_name)
            RolePermission.objects.get_or_create(role=role, permission=permission)


def unseed_permissions(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    names = {name for names in ROLE_PERMISSIONS.values() for name in names}
    # role_permissions rows cascade with their permission (D-12).
    Permission.objects.filter(permission_name__in=names).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0004_rename_employee_to_applicant"),
    ]

    operations = [
        migrations.RunPython(seed_permissions, unseed_permissions),
    ]
