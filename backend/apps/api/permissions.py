"""Server-side RBAC (FR-06) over the project's own tables (docs/decisions.md D-14).

``HasRolePermission.for_code("manage_roles")`` builds a DRF permission class that
passes only when the requesting user's role holds that permission in
``role_permissions``. The lookup runs on every request and nothing is cached in
the session, so a role change takes effect on the user's next request (D-21).
Combined with ``IsAuthenticated`` in front of it, an anonymous request is 401 and
an authenticated one whose role lacks the code is 403 (CLAUDE.md section 6
invariant 4). Django's Group and Permission tables are never consulted.

``may_delete_document`` is the one check that reads a row as well as the role: since CallReady's
C-19 a document's uploader may delete it with ``delete_own_documents``, beside ``manage_documents``.
"""

from django.core.exceptions import ImproperlyConfigured
from rest_framework.permissions import BasePermission

from apps.accounts.models import RolePermission
from apps.core.constants import DELETE_OWN_DOCUMENTS_PERMISSION, MANAGE_DOCUMENTS_PERMISSION


def role_holds(role_id, permission_name: str) -> bool:
    return RolePermission.objects.filter(
        role_id=role_id, permission__permission_name=permission_name
    ).exists()


def may_delete_document(user, document) -> bool:
    """Whether ``user`` may delete ``document``: the one check behind ``DELETE /api/documents/{id}``
    and the detail's ``can_delete`` (CallReady C-19, S3-0d; D-73).

    True when the user's role holds ``manage_documents``, or when it holds ``delete_own_documents``
    and the document's ``uploaded_by`` is the user. Read from ``role_permissions`` with
    ``role_holds``, as every permission is, and never from a role's name: the permission without
    ownership deletes nothing, and ownership without the permission deletes nothing.

    **``document`` must be a row the caller's scope returned** (``scoped_document_or_404`` or
    ``lock_document_or_404`` in ``apps/api/views.py``), and ownership is read from that row alone.
    Nothing here looks a document up, so an uploader whose own document is outside their scope never
    reaches this: the scope's 404 comes first, the same body an unknown id gets (invariant 1).
    """
    if not (user and user.is_authenticated):
        return False
    if role_holds(user.role_id, MANAGE_DOCUMENTS_PERMISSION):
        return True
    return document.uploaded_by_id == user.pk and role_holds(
        user.role_id, DELETE_OWN_DOCUMENTS_PERMISSION
    )


class HasRolePermission(BasePermission):
    permission_name: str | None = None

    @classmethod
    def for_code(cls, permission_name: str) -> type["HasRolePermission"]:
        return type(
            f"HasRolePermission[{permission_name}]",
            (cls,),
            {
                "permission_name": permission_name,
                "message": f"Your role does not hold the '{permission_name}' permission.",
            },
        )

    def has_permission(self, request, view) -> bool:
        if self.permission_name is None:
            # The bare class guards nothing; a route must name the code it needs.
            raise ImproperlyConfigured("Use HasRolePermission.for_code(<permission_name>).")
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return role_holds(user.role_id, self.permission_name)
