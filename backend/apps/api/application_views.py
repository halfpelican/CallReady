"""CallReady's applications routes (CR-01, S2-2; CR-02, S2-3; C-13): applications, their status,
their contacts, and the documents and meetings linked to them. The contract is
``docs/api-contract.md``, "CallReady — CR-01 applications" and "CallReady — CR-02 snapshot", and the
serializers are ``apps/api/application_serializers.py``, which says why both live apart from the
platform's ``views.py`` and ``serializers.py``.

**A session, from either role** (Benjamin's ruling for S2-2). Every view names ``IsAuthenticated``
as its permission (invariant 4: 401 without a valid session), and none adds a permission code to
its ``permission_classes``, because writing one's own applications is not a privileged action.
**One exception, since S2-3b (C-15):** the two link POSTs, ``POST /api/applications/{id}/documents``
and ``.../meetings``, check ``manage_documents`` or ``manage_meetings`` inside the method, after
the scoped lookup, when the narrowing a link makes would take read access from some role
(``require_permission_to_narrow``, below).

**Owner only, and someone else's application is 404, never 403** (C-13). Every lookup starts
from ``own_applications``, the caller's own rows, so the owner rule is written once. An
application that is someone else's and one that does not exist are the same query with the same
answer, ``get_object_or_404``'s own body, and so is a contact id that is not one of this
application's, whoever owns the application it is on (``own_contact_or_404``), as FR-16's
action-item routes answer for an item that is not on the meeting in the path. An Administrator
gets no wider view.

**Every write takes the application's row lock first, before any other lock** (C-13). The body
is validated under it, so the 404 comes before any 400, and a request that is refused tells the
caller nothing about an application they do not own. Under the lock the application cannot be
deleted mid-request: without it a PATCH racing a DELETE would save, with ``update_fields``, a row
that is gone, which Django refuses with a ``DatabaseError`` ("Save with update_fields did not
affect any rows."), a 500; and a contact could be added to an application already deleted, whose
deferred foreign key would fail at commit, a 500 too. Two writes to one application take turns,
and the contact cap is counted under the same lock, so two adds cannot both take the last place.

**The three count caps** (Benjamin's rulings on the security review of S2-2) answer ``409`` with a
``detail`` and a ``code``, nothing written: ``MAXIMUM_CONTACTS_PER_APPLICATION`` on the contacts
POST and ``MAXIMUM_STATUS_EVENTS_PER_APPLICATION`` on the status route, each counted under the
application's lock after the 404 and before the body is read, and ``MAXIMUM_APPLICATIONS_PER_OWNER``
on the create, counted without one (``MAXIMUM_APPLICATIONS_PER_OWNER``'s comment says why a few
over is accepted). The status cap is these routes', not the model's: ``change_status()`` itself
writes any number of events, so a loader or a later route that needs another rule is not bound by
this one. The status code is FR-16's for its 201st action item, ``ACTION_ITEM_LIMIT_MESSAGE``'s
409; the ``code`` is added, as S2-2's brief asks for one, which FR-16's reply does not carry. S2-3
adds two more, ``MAXIMUM_DOCUMENTS_PER_APPLICATION`` and ``MAXIMUM_MEETINGS_PER_APPLICATION``, on
the two link POSTs, counted as the contact cap is.

**Throttled in scope "applications"**, every POST, PATCH and DELETE on these routes in one budget
per user (``APPLICATION_THROTTLE_RATE``), as FR-16's action-item writes share "action_items".
Reading is not throttled. DRF checks the throttle before the view runs, so a 429 is the same for
every id.

**Nothing here logs.** No phone number, name or note is written to any log by these routes; the
module has no logger. Django's own request log records a 4xx or 5xx with its method and path,
which hold only ids.

**A JSON body is bounded before it is parsed**: Django refuses a declared length over its
``DATA_UPLOAD_MAX_MEMORY_SIZE`` (2.5 MiB) with a 400, unread, as on every JSON route here. Inside
it, every text field has a length (``notes`` and ``next_step`` theirs since Benjamin's ruling on the
security review of S2-2), and the lists are bounded by the count caps above, since nothing here is
paginated.

---

**CR-02, S2-3: the owner rule meets the role rule.** An application is its owner's alone; a
document or a meeting is scoped by role (``visible_to_roles``; invariants 1 and 3). Every read of a
linked document or meeting here goes through the platform's own ``scoped_documents`` and
``scoped_meetings`` for the caller's role, re-read on every request (``permission_scope``, or on the
link POSTs ``caller_role``), the one place that predicate is written (D-53). **Since S2-3b (C-15) linking narrows**: it sets the
document's or meeting's ``visible_to_roles`` to the owner's role alone, and it never widens
anything. That replaces S2-3's rule that a link neither widens nor narrows (C-14). So:

- **Linking narrows the target to the owner's role, in the link's own transaction**
  (``apps/applications/links.py``, ``link_document`` and ``link_meeting``), written through the
  model so the platform's cascade re-stamps every chunk of it, summary passages included
  (invariant 2). A target already at exactly the owner's role is not saved, but its chunks are
  re-stamped to match it. Removing the link, or deleting the application, leaves it narrowed:
  nothing here widens. The narrowing happens after every refusal, so a refused link narrows
  nothing.
- **A link never widens, and that is checked.** Under the target's row lock, ``narrow_to_owner``
  refuses, writing nothing, a narrowed list that some role in the ``roles`` table would read where
  it does not read the stored list. The route answers that refusal with the scope's own 404, never
  a 500, inside its transaction, so nothing else the request did stays either.
- **One role read per link request.** The link POSTs read the caller's role once, id and name
  together, from the users row (``caller_role``), right after the application's lock, and use that
  one value for the scoped lookup, the narrowed list and the permission decision. So a role changed
  by someone else during the request cannot give those three different answers: the request is
  decided wholly on the role as it was read, and a narrowing decided on it cannot widen (the guard
  above is the backstop, and the only way a loader's mismatched call is refused).
- **Narrowing that takes read access from a role needs the delete's permission.** Which roles lose
  access is worked out from the platform's effective-roles mapping, for every role in the
  ``roles`` table; when one does, the caller's role must hold ``manage_documents`` for a document
  or ``manage_meetings`` for a meeting, read from ``role_permissions`` for the role read once, and
  refused with the platform's deletes' 403 and message (``require_permission_to_narrow``). Since
  CallReady's C-19 an uploader may also delete their own document with ``delete_own_documents``;
  that code does not satisfy this check, which asks for ``manage_documents`` itself. An
  Applicant owner narrowing a document visible to both roles takes access from no role, since
  Administrators read Applicant material (D-66), and needs nothing more. The code uses no role name
  as a value.
- **The 403's place in the order:** after the target's 404 (scope first, permission second: D-73's
  order, so the 403 is asked only about a target the caller reads, whose ``visible_to_roles`` the
  platform's own replies already show them) and before the link's own 409s, as the platform's FR-16
  writes put their permission before their 409 cap. A caller who may not narrow the target learns
  nothing further about the application's links.
- **Consequences, named rather than designed away.** A second owner whose role differs can hide a
  document or meeting from the first: an Administrator owner who links what an Applicant owner has
  linked narrows it out of the Applicant's scope, and the Applicant's link then behaves as any hidden
  link does, below, ruling 5's disclosure included. Whoever uploaded a document, and every reader
  of a meeting, loses it the same way if their role loses access. A target linked to several of
  one owner's applications is narrowed by the first link and left alone by the rest. A reader who
  still reads a narrowed target sees its new ``visible_to_roles`` in the platform's replies, and so
  that it was narrowed, though not by what.

- **Linking needs both rules.** The caller must own the application (``own_application_or_404``)
  and the document or meeting must be in the caller's role scope now. Either failure is the one
  404, with one body, ``APPLICATION_NOT_FOUND_MESSAGE``, the body an application id naming nothing
  gets: an unknown document id, a document outside the caller's scope and someone else's
  application are the same reply, byte for byte, as S2-2 answers a contact that is not on the
  application in the path.
- **A link whose target the caller's role cannot read is, to that caller, not there.** It is left
  out of the detail, with no stub and no count; it is not counted against the caps; it does not
  satisfy the Applied rule (``Application.has_job_ad_text``, which reads the job ad in the
  owner's scope: through these routes the owner is always the caller); and removing it is the same
  404 as removing a link that does not exist, so the row stays, whatever the snapshot lock would
  say. A 204 there would tell the caller that the document still exists, since deleting a document
  deletes its links (Benjamin's ruling 3), and a 409 ``snapshot_locked`` would tell them the same:
  the "not found" against "not permitted" distinction invariant 1 forbids.
- **One place a hidden link still shows.** A hidden link of a snapshot kind holds its place under
  the conditional unique constraint. In a Draft, where ruling 2 lets the owner remove such a link,
  linking another document of that kind removes the hidden link and adds the new one, a reply
  identical to the one for an application that held none. Outside Draft the hidden link is
  locked, cannot be removed, and the second link is refused with the same 409 a visible holder
  gets (``<kind>_already_linked``), while the detail shows no holder. That 409 tells the owner
  their application still holds a link of that kind they can no longer read, and so that the
  document was narrowed rather than deleted. It is the one disclosure left, it reaches only the
  owner, about a document they linked themselves, and closing it would mean removing a locked
  record of what was sent. Benjamin accepted it as built (his ruling 5, in the repository root's
  ``docs/decisions/2026-12-01-C-14-snapshot-links.md``), and ``test_cr02_scope.py`` pins it.
- **No platform reply gains an application field.** The links' reverse relations have no name, no
  platform serializer reads them, and the platform's delete of a document or meeting answers as
  before. What the platform's replies do show after a link is the narrowing itself: the target's
  ``visible_to_roles``, and its absence from every surface of a role that lost it.

**Locks, and the order they are taken in.** Every write here takes the application's row lock
first, as S2-2's do. The link POSTs then lock the document's or meeting's row, through the scoped
queryset (``select_for_update`` on ``scoped_documents`` or ``scoped_meetings``), before deciding
anything about it, as D-145's four write routes lock theirs with ``lock_document_or_404`` and
``lock_meeting_or_404``. ``delete_document`` and ``delete_meeting`` lock that same row first (D-73's
clarification of 7 October 2026 for documents, D-99 for meetings), so a link insert racing a delete
either takes the row first, and the delete waits and then removes the new link with the rest, or
finds it gone and answers the 404. Without the lock the insert would be
written against a row deleted under it, and its foreign key, which Django declares ``DEFERRABLE
INITIALLY DEFERRED``, would fail at commit: a 500. The unlink routes lock the link row and not the
document or meeting.

**The narrowing is written under that same row lock** (S2-3b): ``narrow_to_owner`` locks the row
again (a no-op in the same transaction), reads the stored list, refuses a widening, updates the row
unless it is narrowed already, and re-stamps the source's chunks with one UPDATE of
``content_chunks`` either way, so a chunk row is locked only by a transaction that already holds
its source's row. Every platform writer of chunks takes the source's row first as well:
``delete_document`` and ``delete_meeting``, ``reprocess_document``, ``manage.py reindex``, FR-16's
``_store`` and ``index_summary`` for the summary passages, and the visibility cascade itself, whose
UPDATE of the source row waits for this lock before it touches a chunk.

Why that order cannot deadlock, checked against the delete paths and FR-16's meeting writers:

1. **Nothing that holds a document's or meeting's row waits for an application's row.** The
   platform's writers that lock a document (``delete_document``, ``reprocess_document``, FR-10's
   classification writes, ``manage.py reindex``) or a meeting (``delete_meeting``, FR-16's
   ``request_summary``, ``add_action_item`` and a run's ``_store``) take no application lock. The
   deletes' cascade into the link tables deletes link rows by the document's or meeting's id, and
   deleting a row that refers to an application takes no lock on the application.
2. **Nothing here holds a link row and then waits for a document or meeting.** A link POST locks
   the application, then the document or meeting, and only then inserts its link, which no one
   else can see until it commits. An unlink locks the application, then its link row, and never a
   document or meeting. So a delete that holds the document and waits for that link row waits for
   the unlink to commit, and then finds the row gone; an unlink that waits for a link row the
   delete holds is answered the 404 once the delete commits.
3. **Two writes to one application take turns on its row**, and DELETE /api/applications/{id}
   cascades into the link tables under that row's lock: against a document's delete the two share
   at most one link row, the pair's own, and one shared row cannot make a cycle.
4. **Chunk rows are taken only after their source's row**, by the narrowing as by every platform
   writer above, so two transactions that both reach a source's chunks have already queued on its
   row, and the first holds both until it commits. Two link POSTs for one target on two
   applications take turns on the target's row, the second finding it narrowed already.

The waits that remain are bounded: a link POST for a document a reprocess is re-embedding waits for
the reprocess while it holds the application's lock, and the deferred foreign key would make the
commit wait for it in any case.
"""

from typing import NamedTuple

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.api.application_serializers import (
    ApplicationCreateSerializer,
    ApplicationDetailSerializer,
    ApplicationEditSerializer,
    ApplicationSerializer,
    ContactSerializer,
    ContactWriteSerializer,
    DocumentLinkWriteSerializer,
    LinkedDocumentSerializer,
    LinkedMeetingSerializer,
    MeetingLinkWriteSerializer,
    StatusChangeSerializer,
)
from apps.api.permissions import role_holds
from apps.api.views import CanManageDocuments, CanManageMeetings
from apps.applications.links import (
    NarrowingRefusedError,
    link_document,
    link_meeting,
    roles_losing_read_access,
)
from apps.applications.models import (
    JOB_AD_REQUIRED_CODE,
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
)
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_COVER_LETTER,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_DRAFT,
    MAXIMUM_APPLICATIONS_PER_OWNER,
    MAXIMUM_CONTACTS_PER_APPLICATION,
    MAXIMUM_DOCUMENTS_PER_APPLICATION,
    MAXIMUM_MEETINGS_PER_APPLICATION,
    MAXIMUM_STATUS_EVENTS_PER_APPLICATION,
    SNAPSHOT_DOCUMENT_KINDS,
)
from apps.retrieval.scoping import (
    UnscopedRequestError,
    permission_scope,
    scoped_documents,
    scoped_meetings,
)

# Every 404 on these routes: get_object_or_404's own wording, restated as the platform restates it
# for documents and meetings (``DOCUMENT_NOT_FOUND_MESSAGE``), so that an application that is not
# the caller's, one that does not exist, and a contact that is not on the application in the path
# are one answer.
APPLICATION_NOT_FOUND_MESSAGE = "No %s matches the given query." % Application._meta.object_name
# PATCH /api/applications/{id} with a "status" key, whatever its value (C-13): refused rather than
# ignored, because a client that sent one meant to change the status, and an edit that silently
# dropped it would let the client believe the status had changed. The code names the route that
# does it, which records the change as a status event.
STATUS_ROUTE_CODE = "use_status_route"
STATUS_ROUTE_MESSAGE = (
    "The status is not changed by an edit. Send it to POST /api/applications/{id}/status, which "
    "records the change. Nothing was saved."
)
# The count caps' 409s, worded as FR-16's ACTION_ITEM_LIMIT_MESSAGE is: what the limit is, and
# what to do. Each carries a code.
TOO_MANY_CONTACTS_CODE = "too_many_contacts"
TOO_MANY_CONTACTS_MESSAGE = (
    f"This application already has {MAXIMUM_CONTACTS_PER_APPLICATION} contacts, the most one "
    "application can hold. Delete one to add another."
)
TOO_MANY_APPLICATIONS_CODE = "too_many_applications"
TOO_MANY_APPLICATIONS_MESSAGE = (
    f"You already have {MAXIMUM_APPLICATIONS_PER_OWNER} applications, the most one account can hold. "
    "Delete one to add another."
)
TOO_MANY_STATUS_CHANGES_CODE = "too_many_status_changes"
TOO_MANY_STATUS_CHANGES_MESSAGE = (
    f"This application's status history already has {MAXIMUM_STATUS_EVENTS_PER_APPLICATION} entries, "
    "the most one application can hold, so its status cannot be changed again. Nothing was changed."
)

# --- CR-02, S2-3 -------------------------------------------------------------------------------
# The rule for Applied (Benjamin's rulings 1 and 4), the code the model's own refusal carries. One
# message for every reason, so the reply never says whether a job ad is linked but unreadable.
JOB_AD_REQUIRED_STATUS_MESSAGE = (
    "Applied needs the job ad's text. Link the job ad as a document of kind job_ad, once its text "
    "has been extracted, then mark the application Applied. Nothing was changed."
)
JOB_AD_REQUIRED_CREATE_MESSAGE = (
    "An application cannot be created as Applied, because it links no job ad yet. Create it with "
    "another status, link the job ad, then mark it Applied. Nothing was saved."
)
# The two caps, worded as the contact cap is.
TOO_MANY_DOCUMENTS_CODE = "too_many_documents"
TOO_MANY_DOCUMENTS_MESSAGE = (
    f"This application already links {MAXIMUM_DOCUMENTS_PER_APPLICATION} documents, the most one "
    "application can hold. Remove one to link another."
)
TOO_MANY_MEETINGS_CODE = "too_many_meetings"
TOO_MANY_MEETINGS_MESSAGE = (
    f"This application already links {MAXIMUM_MEETINGS_PER_APPLICATION} meetings, the most one "
    "application can hold. Remove one to link another."
)
# A second link of what is linked once.
DOCUMENT_ALREADY_LINKED_CODE = "document_already_linked"
DOCUMENT_ALREADY_LINKED_MESSAGE = "This document is already linked to this application. Nothing was changed."
MEETING_ALREADY_LINKED_CODE = "meeting_already_linked"
MEETING_ALREADY_LINKED_MESSAGE = "This meeting is already linked to this application. Nothing was changed."
# One per snapshot kind, each assigned by name rather than built from the kind, so that the web
# app's copy of each can be held equal to it by name (test_in_flight_codes_agreement.py reads
# top-level assignments only; Benjamin's ruling of 2 December 2026, S2-3c). The message names the
# kind, which the client sent.
JOB_AD_ALREADY_LINKED_CODE = "job_ad_already_linked"
RESUME_ALREADY_LINKED_CODE = "resume_already_linked"
COVER_LETTER_ALREADY_LINKED_CODE = "cover_letter_already_linked"
KIND_ALREADY_LINKED_CODES = {
    APPLICATION_DOCUMENT_JOB_AD: JOB_AD_ALREADY_LINKED_CODE,
    APPLICATION_DOCUMENT_RESUME: RESUME_ALREADY_LINKED_CODE,
    APPLICATION_DOCUMENT_COVER_LETTER: COVER_LETTER_ALREADY_LINKED_CODE,
}
KIND_ALREADY_LINKED_MESSAGE = (
    "This application already links a document of kind {kind}, and holds one at most. Remove that "
    "link first; outside Draft it cannot be removed. Nothing was changed."
)
# Benjamin's ruling 2: a link of a snapshot kind is the record of what was sent.
SNAPSHOT_LOCKED_CODE = "snapshot_locked"
SNAPSHOT_LOCKED_MESSAGE = (
    "This link records what was sent with the application, and is removed only while the "
    "application is a Draft. Nothing was changed."
)


class ThrottleWritesMixin:
    """Throttle every method but the safe ones, for a view that also serves a GET: the platform's
    ``ThrottlePostOnlyMixin`` for a view whose writes are PATCH and DELETE as well as POST."""

    def get_throttles(self):
        if self.request.method in SAFE_METHODS:
            return []
        return super().get_throttles()


class ApplicationWriteView(ThrottleWritesMixin, APIView):
    """What every view here shares: a session, and the one write budget."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "applications"


def own_applications(user):
    """The caller's own applications: where every lookup on these routes starts (C-13)."""
    return Application.objects.filter(owner=user)


def own_application_or_404(request, pk, *, lock=False):
    """The caller's application with this id, or the one 404. ``lock=True`` locks its row until
    the caller's transaction ends, the first lock any write here takes."""
    applications = own_applications(request.user)
    if lock:
        applications = applications.select_for_update()
    application = applications.filter(pk=pk).first()
    if application is None:
        raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
    return application


def own_contact_or_404(application, contact_id):
    """The contact with this id, if it is on this application; the application lookup's own 404
    otherwise, whoever owns the application the contact is really on."""
    contact = application.contacts.filter(pk=contact_id).first()
    if contact is None:
        raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
    return contact


def readable_documents(request):
    """The documents the caller's role reads now: the platform's ``scoped_documents``, the one
    place the predicate is written (D-53), for the role re-read on this request."""
    return scoped_documents(role_name=permission_scope(request.user))


def readable_meetings(request):
    """The meetings the caller's role reads now, by role and never by attendance (invariant 3)."""
    return scoped_meetings(role_name=permission_scope(request.user))


def readable_document_links(application, documents):
    """The application's document links whose document is in ``documents``, a scoped queryset: a
    condition on the query, so a link to a document the caller cannot read is never fetched."""
    return ApplicationDocument.objects.filter(application=application, document__in=documents)


def readable_meeting_links(application, meetings):
    """The application's meeting links whose meeting is in ``meetings``, a scoped queryset."""
    return ApplicationMeeting.objects.filter(application=application, meeting__in=meetings)


def application_detail(request, pk):
    """The application as the detail route returns it, its contacts, numbers and history read in
    three more queries rather than one per row, and its links in two: only those whose document or
    meeting the caller's role reads, with only the columns the reply shows (never a transcript,
    extracted text, ``file_path`` or ``content_hash``)."""
    application = (
        own_applications(request.user)
        .prefetch_related("contacts__phone_numbers", "status_events")
        .filter(pk=pk)
        .first()
    )
    if application is None:
        raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
    role_name = permission_scope(request.user)
    document_links = (
        readable_document_links(application, scoped_documents(role_name=role_name))
        .select_related("document")
        .only("kind", "linked_at", "document", "document__title", "document__file_type",
              "document__status")
    )
    meeting_links = (
        readable_meeting_links(application, scoped_meetings(role_name=role_name))
        .select_related("meeting")
        .only("linked_at", "meeting", "meeting__title", "meeting__meeting_date")
    )
    return ApplicationDetailSerializer(
        application,
        context={"document_links": list(document_links), "meeting_links": list(meeting_links)},
    ).data


def contact_reply(contact):
    return ContactSerializer(Contact.objects.prefetch_related("phone_numbers").get(pk=contact.pk)).data


class CallerRole(NamedTuple):
    role_id: object
    role_name: str


def caller_role(request) -> CallerRole:
    """The caller's role, id and name together, read once from the users row (S2-3b).

    The two link POSTs read it here, once, right after the application's lock, and use that one
    value for everything that depends on the role: the scoped lookup of the document or meeting,
    the narrowed list, and the permission decision. Neither ``permission_scope`` nor the permission
    classes are asked again on those routes: each reads the role at its own moment, and the
    permission classes read ``request.user.role_id`` as it was loaded at authentication, so a role
    changed during the request could give the scope, the narrowing and the permission three
    different answers. A row with no role raises ``UnscopedRequestError``, as ``permission_scope``
    does: there is no fallback that would be right.
    """
    row = (
        get_user_model().objects.filter(pk=request.user.pk)
        .values_list("role_id", "role__role_name")
        .first()
    )
    if row is None or not row[1]:
        raise UnscopedRequestError("The requesting user no longer has a role.")
    return CallerRole(*row)


def require_permission_to_narrow(request, view, role, source, narrowed, permission_class):
    """403 unless narrowing ``source`` to ``narrowed`` takes read access from no role, or ``role``
    holds ``permission_class``'s code (C-15, S2-3b).

    ``role`` is the caller's single role read (``caller_role``), and ``narrowed`` the list built
    from it. ``permission_class`` is the platform's own ``CanManageDocuments`` or
    ``CanManageMeetings``, the permission that deletes any such source; an uploader's
    ``delete_own_documents`` (CallReady C-19) is not it and does not pass. Whether the role holds
    it is read from ``role_permissions`` for that role's id, with ``role_holds``, the function the
    permission classes themselves call, and a refusal is the platform's deletes' own:
    ``view.permission_denied`` with the class's message (D-73). Called after the source has been
    resolved, and locked, through the same role's scope, so a source the caller cannot read is the
    404 before this is asked. Which roles lose access is worked out from the platform's
    effective-roles mapping for every role in the ``roles`` table (``apps/applications/links.py``),
    from the source's ``visible_to_roles``, which the platform's document and meeting replies
    already show the same caller: the 403 tells them nothing the 404 rule hides.
    """
    if not roles_losing_read_access(source.visible_to_roles, narrowed):
        return
    if not role_holds(role.role_id, permission_class.permission_name):
        view.permission_denied(request, message=permission_class.message)


def refused(message, code, http_status=status.HTTP_409_CONFLICT):
    """A refusal with a ``detail`` and a ``code``, nothing written."""
    return Response({"detail": message, "code": code}, status=http_status)


def limit_reached(message, code):
    """A count cap's refusal: 409, as FR-16 refuses its 201st action item, with a code."""
    return refused(message, code)


class ApplicationsView(ApplicationWriteView):
    """``GET /api/applications``, the caller's applications, and ``POST``, a new one.

    The list is newest first, by creation time, then by id for two created in the same instant
    (C-12: "most recent" comes from the creation time, never from the random id). It is a plain
    JSON list, as every list in this contract is, holding each application's own fields and no
    contacts or history, which the detail route returns.
    """

    def get(self, request):
        applications = own_applications(request.user).order_by("-created_at", "pk")
        return Response(ApplicationSerializer(applications, many=True).data)

    def post(self, request):
        # Counted without a lock: two creates at once may each see one place left, so an owner
        # can end a few over MAXIMUM_APPLICATIONS_PER_OWNER (its comment in constants.py). Before
        # the body is read, so a full account is told so whatever it sends.
        if own_applications(request.user).count() >= MAXIMUM_APPLICATIONS_PER_OWNER:
            return limit_reached(TOO_MANY_APPLICATIONS_MESSAGE, TOO_MANY_APPLICATIONS_CODE)
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # CR-02 (S2-3): a new application links no job ad, so it cannot start as Applied. Refused
        # here, after the body's own 400s, so that Application.save()'s refusal of the same insert
        # never reaches the client as a 500.
        if serializer.validated_data.get("status") == APPLICATION_APPLIED:
            return refused(JOB_AD_REQUIRED_CREATE_MESSAGE, JOB_AD_REQUIRED_CODE, status.HTTP_400_BAD_REQUEST)
        application = serializer.save(owner=request.user)  # writes the first event too
        return Response(application_detail(request, application.pk), status=status.HTTP_201_CREATED)


class ApplicationDetailView(ApplicationWriteView):
    """``GET``, ``PATCH`` and ``DELETE /api/applications/{id}``.

    PATCH edits any field but ``status``. A body with a ``status`` key is refused with
    ``STATUS_ROUTE_CODE``, under the lock and before anything else is read from it, and nothing is
    saved. The edit is saved with ``update_fields`` that leave ``status`` out
    (``ApplicationEditSerializer``). DELETE removes the application with its contacts, their
    numbers, its status events and, since S2-3, its document and meeting links, a locked snapshot
    included; the documents and meetings themselves stay, narrowed as linking left them (C-15).
    """

    def get(self, request, pk):
        return Response(application_detail(request, pk))

    def patch(self, request, pk):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            if isinstance(request.data, dict) and "status" in request.data:
                return Response(
                    {"detail": STATUS_ROUTE_MESSAGE, "code": STATUS_ROUTE_CODE},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            serializer = ApplicationEditSerializer(application, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(application_detail(request, pk))

    def delete(self, request, pk):
        with transaction.atomic():
            own_application_or_404(request, pk, lock=True).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplicationStatusView(ApplicationWriteView):
    """``POST /api/applications/{id}/status``: the one route that changes a status.

    Through ``Application.change_status()`` and nothing else, with the caller as ``changed_by``:
    one transaction writes the status and one status event, numbered one past the last. A status
    already stored is a success that writes nothing, and the reply is the same application. An
    application whose history holds ``MAXIMUM_STATUS_EVENTS_PER_APPLICATION`` events, the first one
    written on create included, is refused with the 409 before the body is read, whatever status
    the body names.

    **Applied needs the job ad's text** (CR-02, S2-3): a change to Applied, from any other status,
    is refused with ``409 {"detail", "code": "job_ad_required"}`` unless
    ``Application.has_job_ad_text()`` holds, which reads the job ad through the application owner's
    role scope; through this route the owner is always the caller, so it is the caller's scope too.
    The route checks it under the application's lock, after the body, before it calls
    ``change_status()``, which checks it again under the same lock. Between the two reads the ad
    can be deleted, narrowed or reprocessed by someone else, since nothing here locks the
    document, so the model's ``ValidationError`` is caught too and answered with the same 409:
    either way it never reaches the client as a 500. Applied already stored is the success that
    writes nothing, never refused.
    """

    def post(self, request, pk):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            # Under the lock and before the body is read, as the contact cap is: a full history
            # refuses every request, the status already stored included, since which status was
            # asked for is not read until after this.
            if application.status_events.count() >= MAXIMUM_STATUS_EVENTS_PER_APPLICATION:
                return limit_reached(TOO_MANY_STATUS_CHANGES_MESSAGE, TOO_MANY_STATUS_CHANGES_CODE)
            serializer = StatusChangeSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            new_status = serializer.validated_data["status"]
            # ``application.status`` was read under the lock, so it is the stored status.
            if (
                new_status == APPLICATION_APPLIED
                and application.status != APPLICATION_APPLIED
                and not application.has_job_ad_text()
            ):
                return refused(JOB_AD_REQUIRED_STATUS_MESSAGE, JOB_AD_REQUIRED_CODE)
            try:
                application.change_status(new_status, changed_by=request.user)
            except ValidationError as refusal:
                if getattr(refusal, "code", None) != JOB_AD_REQUIRED_CODE:
                    raise
                return refused(JOB_AD_REQUIRED_STATUS_MESSAGE, JOB_AD_REQUIRED_CODE)
            return Response(application_detail(request, pk))


class ApplicationContactsView(ApplicationWriteView):
    """``POST /api/applications/{id}/contacts``: a contact, with any numbers, added to the
    application in one transaction."""

    def post(self, request, pk):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            # Under the lock, so two adds cannot both take the last place.
            if application.contacts.count() >= MAXIMUM_CONTACTS_PER_APPLICATION:
                return limit_reached(TOO_MANY_CONTACTS_MESSAGE, TOO_MANY_CONTACTS_CODE)
            serializer = ContactWriteSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            contact = serializer.save(application=application)
            return Response(contact_reply(contact), status=status.HTTP_201_CREATED)


class ApplicationContactView(ApplicationWriteView):
    """``PATCH`` and ``DELETE /api/applications/{id}/contacts/{contact_id}``.

    A ``phone_numbers`` list in a PATCH replaces the contact's numbers, in the same transaction as
    the rest of the edit; leaving the key out leaves them alone. DELETE removes the contact and its
    numbers. Both take the application's row lock first, so they take turns with every other write
    to the application, the contact's numbers included.
    """

    def patch(self, request, pk, contact_id):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            contact = own_contact_or_404(application, contact_id)
            serializer = ContactWriteSerializer(contact, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            return Response(contact_reply(contact))

    def delete(self, request, pk, contact_id):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            own_contact_or_404(application, contact_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- CR-02, S2-3: the snapshot's links ----------------------------------------------------------
# The module docstring has the owner rule against the role rule, the narrowing, the hidden link, and
# the lock order. Each route answers in S2-2's order: 401, the CSRF 403, 429, the application's 404,
# the cap's 409 (POST), then the body's 400, the document's or meeting's 404, since S2-3b the
# narrowing's 403 (POST), and the link's own 409s. Only a link that passes all of them narrows.


class ApplicationDocumentsView(ApplicationWriteView):
    """``POST /api/applications/{id}/documents``: link a document, ``{"document": id, "kind": k}``.

    In one transaction, under the application's lock: the cap, counted over the links whose
    document the caller's role reads; the body; the document, read and locked through the caller's
    scope, so an unknown id and one outside the scope are the one 404; the permission to narrow it,
    when narrowing takes read access from any role (C-15); a document linked already; a snapshot
    kind already held. A hidden holder of that kind in a Draft is replaced (the module docstring).
    Then ``link_document`` narrows the document to the owner's role and writes the link. 201 with
    the link as the detail lists it. Any status may link a document, so a resume or cover letter
    left out can still be added after Applied (Benjamin's ruling 2).
    """

    def post(self, request, pk):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            # The caller's role, read once (caller_role): the scope, the narrowed list and the
            # permission decision below all use this one value.
            role = caller_role(request)
            narrowed = [role.role_name]
            documents = scoped_documents(role_name=role.role_name)
            if readable_document_links(application, documents).count() >= MAXIMUM_DOCUMENTS_PER_APPLICATION:
                return limit_reached(TOO_MANY_DOCUMENTS_MESSAGE, TOO_MANY_DOCUMENTS_CODE)
            serializer = DocumentLinkWriteSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            # Locked through the scope, as lock_document_or_404 locks it (D-145): a delete that
            # holds the row is waited for, and the row is then read again, so a document deleted or
            # narrowed meanwhile is the 404. Only the columns the reply shows, and the list the
            # narrowing is judged from.
            document = (
                documents.select_for_update()
                .only("id", "title", "file_type", "status", "visible_to_roles")
                .filter(pk=serializer.validated_data["document"])
                .first()
            )
            if document is None:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
            # C-15: the permission deleting the document needs, if narrowing it takes read access
            # from any role. After the scope's 404, as the platform's delete orders them (D-73).
            require_permission_to_narrow(request, self, role, document, narrowed, CanManageDocuments)
            links = ApplicationDocument.objects.filter(application=application)
            if links.filter(document=document).exists():
                return refused(DOCUMENT_ALREADY_LINKED_MESSAGE, DOCUMENT_ALREADY_LINKED_CODE)
            kind = serializer.validated_data["kind"]
            if kind in SNAPSHOT_DOCUMENT_KINDS:
                holder = links.filter(kind=kind).first()
                if holder is not None:
                    holder_readable = documents.filter(pk=holder.document_id).exists()
                    if holder_readable or application.status != APPLICATION_DRAFT:
                        return refused(
                            KIND_ALREADY_LINKED_MESSAGE.format(kind=kind), KIND_ALREADY_LINKED_CODES[kind]
                        )
                    # A holder the caller cannot read, in a Draft, where ruling 2 lets the owner
                    # remove it: replaced, so the reply is the one for an application that held none.
                    holder.delete()
            # Every refusal is behind us, so nothing refused has narrowed anything. Narrow and link
            # in one transaction (apps/applications/links.py), under the row lock taken above. A
            # narrowing links.py refuses (one that would widen) is the scope's own 404, raised
            # inside this transaction, so it rolls back a hidden holder's removal above as well.
            try:
                link = link_document(application, document, kind, owner_scope_just_read=narrowed)
            except NarrowingRefusedError:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE) from None
            return Response(LinkedDocumentSerializer(link).data, status=status.HTTP_201_CREATED)


class ApplicationDocumentView(ApplicationWriteView):
    """``DELETE /api/applications/{id}/documents/{document_id}``: unlink a document. The document
    itself is not touched: it stays narrowed to the owner's role, as linking left it (C-15).

    The link is read, and locked, only if its document is in the caller's scope: a link to a
    document the caller cannot read is the same 404 as one that does not exist, and stays (the
    module docstring says why). A link of a snapshot kind outside Draft is refused with
    ``409 snapshot_locked`` (Benjamin's ruling 2; ``ApplicationDocument.locked_at``). 204.
    """

    def delete(self, request, pk, document_id):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            link = (
                readable_document_links(application, readable_documents(request))
                .select_for_update()
                .filter(document_id=document_id)
                .first()
            )
            if link is None:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
            if link.locked_at(application.status):
                return refused(SNAPSHOT_LOCKED_MESSAGE, SNAPSHOT_LOCKED_CODE)
            link.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApplicationMeetingsView(ApplicationWriteView):
    """``POST /api/applications/{id}/meetings``: link a meeting, ``{"meeting": id}``.

    ``ApplicationDocumentsView`` without kinds: the cap over the readable links, the body, the
    meeting read and locked through the caller's scope (one 404 for unknown and out of scope), the
    permission to narrow it (``manage_meetings``, when narrowing takes access from a role), a
    meeting linked already; then ``link_meeting`` narrows it to the owner's role, its summary
    passages with it, and writes the link. 201 with the link as the detail lists it. Creating a
    meeting on an application is S6-4's; this links one that exists.
    """

    def post(self, request, pk):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            role = caller_role(request)  # read once, as the document link reads it
            narrowed = [role.role_name]
            meetings = scoped_meetings(role_name=role.role_name)
            if readable_meeting_links(application, meetings).count() >= MAXIMUM_MEETINGS_PER_APPLICATION:
                return limit_reached(TOO_MANY_MEETINGS_MESSAGE, TOO_MANY_MEETINGS_CODE)
            serializer = MeetingLinkWriteSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            # Locked through the scope, as lock_meeting_or_404 locks it (D-145); never the
            # transcript, which the reply does not carry.
            meeting = (
                meetings.select_for_update()
                .only("id", "title", "meeting_date", "visible_to_roles")
                .filter(pk=serializer.validated_data["meeting"])
                .first()
            )
            if meeting is None:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
            require_permission_to_narrow(request, self, role, meeting, narrowed, CanManageMeetings)
            if ApplicationMeeting.objects.filter(application=application, meeting=meeting).exists():
                return refused(MEETING_ALREADY_LINKED_MESSAGE, MEETING_ALREADY_LINKED_CODE)
            try:
                link = link_meeting(application, meeting, owner_scope_just_read=narrowed)
            except NarrowingRefusedError:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE) from None
            return Response(LinkedMeetingSerializer(link).data, status=status.HTTP_201_CREATED)


class ApplicationMeetingView(ApplicationWriteView):
    """``DELETE /api/applications/{id}/meetings/{meeting_id}``: unlink a meeting, at any status.
    The meeting itself is not touched, and stays narrowed as linking left it. A link to a meeting
    the caller cannot read is the 404, as for a document. 204."""

    def delete(self, request, pk, meeting_id):
        with transaction.atomic():
            application = own_application_or_404(request, pk, lock=True)
            link = (
                readable_meeting_links(application, readable_meetings(request))
                .select_for_update()
                .filter(meeting_id=meeting_id)
                .first()
            )
            if link is None:
                raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
            link.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
