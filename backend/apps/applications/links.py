"""Linking a document or meeting to an application narrows it to the owner's role (CR-02; C-15, S2-3b).

C-15, Benjamin's ruling of 1 December 2026: "Everything CallReady creates is visible to the owner
role only by default ... any Document or Meeting created through or linked to an application.
Sharing is always an explicit act. New CallReady code checks permissions, never role names." For a
link that means: **linking a document or meeting sets its ``visible_to_roles`` to the owner's role
alone, in the same transaction as the link.** This replaces C-14's rule that a link never narrows.
**A link never widens anything**, and that is checked, not assumed: ``narrow_to_owner`` refuses,
writing nothing, a narrowed list that some role would read where it did not read the stored one.
Removing a link, or deleting the application, widens nothing back: there is no widening route
(sharing is P-14's).

``link_document`` and ``link_meeting`` are the one place a link narrows. They check no permission
and no scope: a caller that answers a client does that first, as the routes do.

**Which callers pass the narrowed list.** The link routes read the caller's role once, at the top
of the request, from the users row, and use that one value for the scoped lookup, the permission
decision and the narrowed list, which they pass in as ``owner_scope_just_read`` (the caller is
always the owner). A caller with no request, such as S2-6's loader
(``apps/applications/demo_data.py``), leaves it out, and it is derived from the owner's role,
re-read from the owner's row then (``owner_scope``).

**``owner_scope_just_read`` is keyword-only, and named for what it must be** (S2-6's first step;
C-15's row for S2-6, ruled by Benjamin on 1 December 2026 after the second security review of
S2-3b). It is the owner's role, as the caller has just read it from the owner's row. A caller that
passed any other list could narrow an item out of its own owner's reach, so it can never be given
by position, where a list meant for something else could land in it unnoticed.
``apps/applications/tests/test_links.py`` pins that a positional list is a ``TypeError``.

**Written through the model, so the chunks follow** (invariant 2). The narrowing is
``source.save(update_fields=["visible_to_roles"])`` on a ``Document`` or ``Meeting``, whose
``VisibilityCascadeMixin`` re-stamps every ``ContentChunk`` of that source in the same transaction,
a meeting's AI-generated summary passages included (they share its source id). A source already
at the narrowed list is not saved, but its chunks are re-stamped all the same, with the platform's
``restamp_chunks``, so that after any link every chunk carries the narrowed list even where a write
that goes around the cascade had left them disagreeing (``apps/core/visibility.py``, D-144). Never
``_base_manager``, a queryset built by hand, ``loaddata``, ``save_base()``, raw SQL or a direct
write to a chunk's stamp.

**What goes around this module.** A link created any other way links without narrowing:
``ApplicationDocument.objects.create()``, ``ApplicationMeeting.objects.create()``, their
``bulk_create()``, ``loaddata`` and raw SQL. Nothing in the routes does that; the tests' builders
do, on purpose and under names that say so, to set up a link without the narrowing.

**Who reads afterwards.** The stored list is one role's name, the value the platform's own scoping
stores (D-11). The platform's effective roles then decide who reads it (D-66): a document narrowed
to an Applicant owner's role is still read by Administrators, and one narrowed to an Administrator
owner's role is read by Administrators only. The code uses no role name as a value: roles come
from the ``roles`` table and from the owner's or caller's row.

**It reads ``Document.objects`` and ``Meeting.objects`` directly**, in ``narrow_to_owner``, to lock
and re-read one row by primary key, a row the route has already resolved and locked through the
caller's scope, as ``apps/documents/deletion.py`` does. ``apps/api/tests/test_source_rows_fail_closed.py``
scans this package since S2-3b and names that read among its permitted exceptions, with this
reason.
"""

from django.db import transaction

from apps.accounts.models import Role
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.core.visibility import VISIBILITY_FIELD, restamp_chunks
from apps.documents.models import Document
from apps.meetings.models import Meeting
from apps.retrieval.scoping import effective_roles, permission_scope


class NarrowingRefusedError(RuntimeError):
    """A narrowing this module will not write; nothing was written. The routes answer it with the
    scope's own 404, never a 500: the cases it covers are a caller whose role, as the narrowing
    found it, does not fit the item the scope resolved."""


class OwnerCannotReadError(NarrowingRefusedError):
    """The narrowed list's own role would not read it, which the platform's effective roles never
    allow today (each role's effective roles include itself)."""


class NarrowingWouldWidenError(NarrowingRefusedError):
    """Some role would read the narrowed list and does not read the stored one: the "narrowing"
    would widen. Reached when the narrowed list and the item disagree, as for a loader that links
    an Administrator-only item to an Applicant owner's application."""


def owner_scope(application) -> list[str]:
    """The ``visible_to_roles`` a linked document or meeting is narrowed to when the caller passes
    none: the owner's role alone, re-read from the owner's row now (``permission_scope``)."""
    return [permission_scope(application.owner)]


def reads(role_name: str, visible_to_roles) -> bool:
    """Whether ``role_name`` reads a row carrying ``visible_to_roles``.

    The platform's rule, ``apps/retrieval/scoping.py``'s ``_in_scope``: the list overlaps the role's
    effective roles (D-66), and a role with none reads nothing. It is restated here for a list held
    in memory, because the question is asked about a list not yet written.
    ``apps/applications/tests/test_links.py`` holds the two to the same answers.
    """
    return not set(effective_roles(role_name)).isdisjoint(visible_to_roles)


def _existing_roles() -> list[str]:
    return list(Role.objects.values_list("role_name", flat=True))


def roles_losing_read_access(current, narrowed) -> list[str]:
    """Every role in the ``roles`` table that reads a row carrying ``current`` and would not read
    it carrying ``narrowed``. Empty when the narrowing takes access from no role, as when an
    Applicant owner narrows a document visible to both roles, which Administrators still read."""
    return sorted(name for name in _existing_roles() if reads(name, current) and not reads(name, narrowed))


def roles_gaining_read_access(current, narrowed) -> list[str]:
    """Every role in the ``roles`` table that would read a row carrying ``narrowed`` and does not
    read it carrying ``current``. A link may write only a list for which this is empty."""
    return sorted(name for name in _existing_roles() if reads(name, narrowed) and not reads(name, current))


def narrow_to_owner(application, source, *, owner_scope_just_read=None) -> bool:
    """Set ``source``'s ``visible_to_roles`` to the narrowed list, the owner's role alone, through
    the model, and make every chunk of it carry the same list. Returns whether the source row was
    written.

    ``source`` is a ``Document`` or a ``Meeting``. ``owner_scope_just_read``, keyword-only, is the
    routes' single role read (the module docstring); left out, the narrowed list is
    ``owner_scope(application)``. Under the source's row lock,
    taken here (through the routes the same transaction holds it already), the stored list is read
    again and the narrowing refused, writing nothing, if it would widen
    (``NarrowingWouldWidenError``) or if the narrowed list's role would not read it
    (``OwnerCannotReadError``). Otherwise the source is saved naming only ``visible_to_roles``,
    which re-stamps its chunks through ``VisibilityCascadeMixin``; or, when the stored list is the
    narrowed one already, the source is not saved and its chunks are re-stamped with
    ``restamp_chunks``, one UPDATE that changes nothing where they agree.
    """
    narrowed = list(owner_scope(application) if owner_scope_just_read is None else owner_scope_just_read)
    if len(narrowed) != 1 or not reads(narrowed[0], narrowed):
        raise OwnerCannotReadError("A link narrows to one role, which must read what it is narrowed to.")
    if isinstance(source, Document):
        rows = Document.objects
    elif isinstance(source, Meeting):
        rows = Meeting.objects
    else:
        raise TypeError("Only a Document or a Meeting is linked to an application.")
    with transaction.atomic():
        stored = list(rows.select_for_update().values_list(VISIBILITY_FIELD, flat=True).get(pk=source.pk))
        if roles_gaining_read_access(stored, narrowed):
            raise NarrowingWouldWidenError("The narrowed list would let a role read what it does not read now.")
        setattr(source, VISIBILITY_FIELD, narrowed)
        if stored == narrowed:
            restamp_chunks(source_type=source.visibility_source_type, source_ids=[source.pk],
                           visible_to_roles=narrowed)
            return False
        source.save(update_fields=[VISIBILITY_FIELD])
        return True


def link_document(application, document, kind, *, owner_scope_just_read=None) -> ApplicationDocument:
    """Narrow ``document`` to the owner's role and link it to ``application`` as ``kind``, in one
    transaction: if the link cannot be written, the narrowing and its chunk re-stamp roll back with
    it, and a refused narrowing writes no link. Checks nothing else: the scope, the permission, the
    caps, the one-per-kind rule, the snapshot lock and the kind itself are the caller's (the routes
    check them first). ``owner_scope_just_read`` as ``narrow_to_owner``."""
    with transaction.atomic():
        narrow_to_owner(application, document, owner_scope_just_read=owner_scope_just_read)
        return ApplicationDocument.objects.create(application=application, document=document, kind=kind)


def link_meeting(application, meeting, *, owner_scope_just_read=None) -> ApplicationMeeting:
    """``link_document`` for a meeting, which has no kind."""
    with transaction.atomic():
        narrow_to_owner(application, meeting, owner_scope_just_read=owner_scope_just_read)
        return ApplicationMeeting.objects.create(application=application, meeting=meeting)
