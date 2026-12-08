"""CallReady's sync route (CR-06, S2-5): ``GET /api/sync``, every application of the token's user,
with its contacts and their numbers, the titles of its linked documents and meetings, and its
prep-card state, in one reply. The phone replaces its read cache from it in one write transaction
(C-12, "The cache"). The design is the repository root's
``docs/decisions/2026-11-30-C-12-phone-cache-and-outbox.md``, "Addition, S2-5": Benjamin's rulings
before the build (one reply, no paging; the titles of linked documents and meetings), what was
decided within the plan and in the build, his rulings after the reviews (one reply stands, with its
size corrected; a blank or unknown link kind is tolerated), and what is known and accepted. The
contract is ``docs/api-contract.md``, "CallReady — CR-06 sync". Named
``application_*.py``, as CallReady's modules in this package are, so that the scan of CallReady's
code for role names (``apps/applications/tests/test_links.py``) reads this one too.

**A device token, and no session** (C-02, rulings 2 and 3). The view names
``DeviceTokenAuthentication`` and nothing else, so a signed-in browser session is the 401 a request
with no credentials gets, ``WWW-Authenticate: Bearer``; a request carrying both a session cookie and
a token is the token's user, and the session is never read. ``apps/api/tests/cr06_routes.py`` lists
the route in ``TOKEN_ROUTES``, so ``test_configuration.py`` holds its authenticators to that list.

**Owner only, whatever the role** (C-13 ruling 1, C-15). Every read starts from
``application_views.own_applications``, the one place the owner rule is written: the applications,
and the contacts, numbers and links reached through them. No permission code is checked and no role
is compared; an Administrator's token returns that Administrator's own applications and nothing
more.

**Linked documents and meetings are read as the detail route reads them** (C-14, C-15): only those
whose document or meeting the user's role reads now, through the platform's ``scoped_documents`` and
``scoped_meetings`` (D-53), as a condition on the query, so a link the role cannot read is never
fetched and leaves no trace: no stub, no count. **The role is read once**, by
``application_views.caller_role``, the link routes' own reading, inside the snapshot below, so the
role and the rows it scopes are read at one instant. Each document is sent as ``document_id``,
``title`` and ``kind``, each meeting as ``meeting_id``, ``title`` and ``meeting_date``: the detail
route's names for the same values. Never their text, file, path, status or visibility. A link's
``kind`` is sent as stored, null when blank: the routes store only the four kinds, but the model and
the database accept any text, and Benjamin ruled that a link with a blank or unknown kind is
tolerated rather than a 500 (C-12, "Addition, S2-5", "Ruled after the reviews";
``application_serializers.UNKNOWN_KIND_POSITION``).

**The reply.** A JSON list, newest application first by ``created_at``, then by id for two created
in one instant, as ``GET /api/applications`` orders it (C-12, "The cache", the bullet "'Most
recent' no longer comes from the id"). Each application carries the detail route's fields
(``application_serializers.APPLICATION_FIELDS``) under the detail route's names, then ``contacts``,
``documents``, ``meetings`` and ``prep_card``. The orders under it are the detail route's, by the
detail route's own key functions: contacts by name then id, numbers by number then id
(``contact_order``, ``phone_number_order``), documents by kind, a blank or unknown kind after the
four, then link time then id, meetings by date then link time then id (``document_link_order``,
``meeting_link_order``). ``prep_card`` is null on every application until S6-2 fills it for live
ones; it is in the reply from the start so the phone's reader does not change (C-12, "Addition,
S2-5", "Decided within the plan").

- **A blank text field is sent as null, never as ``""``**, at every depth, ``source`` above all
  (C-13, which was written when the phone failed to read an empty source; since S4-1 it reads an
  empty or null source as not recorded, and the sync still sends null). Only the empty string is
  blank: the routes trim what they store, so whitespace alone never reaches a stored text (C-12,
  "Addition, S2-5", "Decided in the build").
- **Left out on purpose:** the owner and every user id, name or email; ``changed_by`` and the whole
  status history (C-12, "Addition, S2-5", "Decided within the plan": the phone has no table for it);
  a number's ``valid`` flag, which the phone does not hold and which would cost a libphonenumber
  parse for every number in the reply ("Decided in the build"); a linked document's extracted text,
  file name, path, format, status and ``visible_to_roles``; a meeting's transcript, summary and
  attendees; anything of a device token. Every key in the reply is written out below, so nothing
  reaches it by accident.

**One snapshot** (the S2-5 brief's point 10). The phone replaces its cache with the reply, so the
reply must be one state of the data, never part before and part after a write that lands while it is
being read. Its reads are six queries, the role and five reads of rows, and under PostgreSQL's
default READ COMMITTED each would see whatever had committed when it began. So ``one_snapshot``
runs them in one transaction whose first statement is
``SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY``: every query in it sees the database
as it stood at the first one, and the transaction can write nothing. The reads take no row locks,
so no writer waits for a sync and a sync waits for no writer. The same snapshot means a document or
meeting narrowed while a sync is being read can still be in that reply, as the state when its reads
began. Separately, a token revoked while a sync is being read does not stop it, because the token is
judged once, by the authenticator, before this transaction starts, and not again (C-12, "Addition,
S2-5", "Known and accepted", has both).

- **Why it can be outermost.** ``SET TRANSACTION`` must come before any query in its transaction and
  cannot be given inside a savepoint. The project does not set ``ATOMIC_REQUESTS`` (a test pins it),
  so a request runs in autocommit, and the authenticator's queries, the token lookup and its hourly
  ``last_used_at`` write, have committed before the view starts. The view's block is then the
  outermost transaction, and the statement is its first.
- **``durable=True`` keeps it so.** Django refuses a durable block nested in any other atomic block,
  with a ``RuntimeError``, except inside the blocks its own ``TestCase`` opens around a test. So if
  ``ATOMIC_REQUESTS`` were ever turned on, or a caller wrapped this view in a transaction, the route
  would fail loudly, a 500, rather than quietly read under READ COMMITTED. A test turns the setting
  on and pins that, and another wraps the request in a transaction of its own.
- **Under the test runner.** pytest-django's ordinary ``django_db`` test runs inside such a
  ``TestCase`` block, which has already run queries, so there ``one_snapshot`` cannot set the
  isolation and does not try: the reads take the enclosing transaction's, and nothing concurrent
  runs in those tests. ``apps/api/tests/test_cr06_sync_snapshot.py`` runs with
  ``transaction=True``, where the block is outermost as in production, and shows a write committed by
  another connection in the middle of a sync absent from its reply.

**A fixed number of queries**, whatever the number of applications, contacts, numbers or links: the
role, then the applications, the contacts, the numbers, the document links and the meeting links,
one query each. The applications are read by a direct predicate on the owner; the contacts, the
numbers and the links by a subquery on the owner's applications (and, for the links, on the role's
scope), never by a list of ids, so no query's parameters grow either. Six queries, and the
``SET TRANSACTION`` before them. The contacts and numbers are read as plain rows, named tuples of
the columns the reply sends, rather than model instances, so no model instance, with its state and
every column of its table, is built for each one: less memory and time per row, by an amount not
measured.

**The size of the reply, measured at S3-2b.** The whole reply is built in memory before it is
sent. At the limits (2,000 applications, 50 contacts each, 10 numbers each) it is 108,814,001 bytes
of JSON, and building and rendering it raised the server process's memory by about 1 GB (C-12,
"Addition, S3-2b"; ``docs/api-contract.md``, "CallReady — CR-06 sync", "The size of the reply").

**One sync at a time** (S3-2b; C-21, ruling 5; Benjamin's ruling 1 on the measurement). Before any
read, ``get`` takes this user's slot and then the server's one slot
(``apps/api/application_sync_slot.py``). A user whose own sync holds their slot is refused with 429
``sync_in_flight``; a request that finds the server's slot held by another user's sync is refused
with 429 ``sync_busy``, and gives its own slot back at once. Both carry ``Retry-After``
(``SYNC_REFUSED_RETRY_SECONDS``) and a ``code``, so a client tells them apart from the rate's 429,
whose body has only ``detail``. A refusal runs none of the five reads: its only queries are the
authenticator's, before the view, the token's lookup and, at most once an hour, the write of the
token's last use.

**The slots are held until the reply has been handed over, not until ``get`` returns.** ``get``
returns a ``SyncResponse`` holding the slots. Django then renders it (DRF's ``JSONRenderer``, about
1 s at the limits), and the WSGI server takes the bytes and calls the response's ``close()``.
Waitress 3.0.2 calls it once it has copied the reply's one chunk into its own output buffer, which
it spools to a file above 1 MB, and before the client has read it all (``waitress/task.py``,
``execute``; ``channel.py``, ``write_soon``). Released when ``get`` returned, the slot would be
free for a second sync while the first reply's list of dicts and its rendered bytes were still in
memory. Every path releases, once (``SyncSlots.release`` does nothing a second time):

- **Success:** ``SyncResponse.close()``, under Waitress and under Django's test client alike, which
  both close a response once they have taken its content.
- **An exception while building:** ``get`` releases before it re-raises, so the 500 holds nothing.
- **An exception while rendering:** ``SyncResponse.rendered_content`` releases before it re-raises.
  Django then answers its own 500 and never closes this response, so the close alone would miss it.
- **A client that disconnects:** Waitress's ``finally`` still closes the response. A client that
  leaves before the reply is ready does not end the work: the slots stay held until the reply has
  been built and rendered, and Waitress closes the response once it finds the connection gone.
- **Another response leaving in this one's place:** a middleware below
  ``ReleaseSyncSlotsMiddleware`` that raises after ``get`` has returned, so that Django answers for
  the exception instead (a 500 for a database failure; a 400 for Django's ``SessionInterrupted``,
  raised from the session middleware's ``process_response``), or that returns a response of its
  own. ``get`` keeps the slots on the request too, and
  that middleware releases them unless the response coming back up is the ``SyncResponse`` holding
  them (``apps/api/application_sync_slot.py``).

What can still miss the release is named in ``application_sync_slot.py``: the process killed or
dying before it runs, a server that never closes the response it was handed,
``NeverCacheApiMiddleware`` above it raising, and Django's WSGI handler failing after the middleware
stack and before the server has the response. A restart empties the slots in the first case; the
slots' timeout covers the other three. When the release middleware or ``rendered_content`` frees
the slots, this response is never closed, so its reply stays in memory until Python's collector
runs (C-12, "What S3-2b built"; recorded, not fixed, by Benjamin's ruling 7 there).

**The reply is let go at the close** (S3-2b; C-12, "Addition, S3-2b", point 5). DRF ties a response
into reference cycles: ``rendered_content`` stores the response in its own ``renderer_context``, and
that context holds the view, whose ``response`` attribute is the response. So a sync's reply, the
list of dicts and the rendered bytes, outlived its request until Python's cyclic garbage collector
next ran, which is set off by later allocations: in S3-2b's measurement, 150 s with no request
freed nothing. ``SyncResponse.close()`` breaks both links, so the reply is freed as soon as the
WSGI server drops the response, by reference counting alone.

**Throttled in its own scope, ``sync``**, per user (``SYNC_THROTTLE_RATE``). DRF checks the token,
then the permission, then the rate, all before the view runs and before it looks at the method. So
the order of refusals is a 401 (no credentials, or the one body for a token that is not live), then
the rate's 429, then the 405 for any method but GET, then, for a GET, the slots' 429s, then the
200. A request refused with the 401 spends nothing; every request past it does, a 405 and a slot's
429 included, and past the rate even a refused method gets the rate's 429. The transcription route
orders its rate and its slots the same way.

**Only GET.** ``http_method_names`` is ``["get"]``, so every other method, ``HEAD`` and ``OPTIONS``
included, is the 405 once the token and the rate have passed (``Allow: GET``). ``HEAD`` would do a
whole sync's work for no body. On the other routes, until S3-2c, a caller past a route's checks got
``OPTIONS`` answered with the view's name and, where it had one, its docstring; since then every
route answers it with the 405 once its own 401, 403 or 429 have not come first
(``DEFAULT_METADATA_CLASS`` is ``None``), as this one always did.

**Nothing here logs**, and every reply is never-cached by ``config.middleware`` (D-76).
"""

from collections import defaultdict
from contextlib import contextmanager

from django.db import DEFAULT_DB_ALIAS, transaction
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.api.application_serializers import (
    contact_order,
    document_link_order,
    meeting_link_order,
    phone_number_order,
)
from apps.api.application_sync_slot import SyncSlots, keep_on_request, take_sync_slots
from apps.api.application_views import caller_role, own_applications
from apps.applications.device_tokens import DeviceTokenAuthentication
from apps.applications.models import ApplicationDocument, ApplicationMeeting, Contact, PhoneNumber
from apps.core.constants import SYNC_BUSY_CODE, SYNC_IN_FLIGHT_CODE, SYNC_REFUSED_RETRY_SECONDS
from apps.retrieval.scoping import scoped_documents, scoped_meetings

# The first statement of the sync's own transaction (the module docstring's "One snapshot").
SNAPSHOT_STATEMENT = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"

# The two slot refusals' texts (the module docstring's "One sync at a time"). Neither is a sign-out,
# and neither suggests one: nothing changed, and the same request can be sent again later.
SYNC_REFUSAL_MESSAGES = {
    SYNC_IN_FLIGHT_CODE: (
        "A sync for this account is already running. Nothing was sent; try again in a moment."
    ),
    SYNC_BUSY_CODE: "The server is busy with another sync. Nothing was sent; try again in a moment.",
}

# DRF's own fields, so a date and a time are written exactly as the detail route writes them: a date
# YYYY-MM-DD, a time ISO 8601 in the server's time zone.
_DATE = serializers.DateField()
_TIME = serializers.DateTimeField()


@contextmanager
def one_snapshot(using=DEFAULT_DB_ALIAS):
    """One read-only transaction, at REPEATABLE READ when it is the outermost one (the module
    docstring's "One snapshot"). Yields whether the isolation was set: ``False`` only inside the
    test runner's own block, the one enclosing block ``durable=True`` lets through."""
    connection = transaction.get_connection(using)
    outermost = not connection.in_atomic_block
    with transaction.atomic(using=using, durable=True):
        if outermost:
            with connection.cursor() as cursor:
                cursor.execute(SNAPSHOT_STATEMENT)
        yield outermost


def text(value):
    """A stored text as the sync sends it: ``None`` for the empty string, the text otherwise
    (C-13)."""
    return None if value == "" else value


# --- The five reads of rows, each one query, all inside one_snapshot --------------------------------
# The sixth query is the role, application_views.caller_role, which sync_reply calls first.


def read_applications(user):
    """The user's applications, by a direct predicate on the owner, newest first, then by id: the
    list route's order."""
    return list(own_applications(user).order_by("-created_at", "pk"))


def read_contacts(user):
    """Every contact on the user's applications, as rows of the columns the reply sends."""
    return list(
        Contact.objects.filter(application__in=own_applications(user))
        .values_list("id", "application_id", "name", "organisation", "role", "email", named=True)
    )


def read_phone_numbers(user):
    """Every number of every contact on the user's applications, as rows."""
    return list(
        PhoneNumber.objects.filter(contact__application__in=own_applications(user))
        .values_list("id", "contact_id", "e164", "label", named=True)
    )


def read_document_links(user, role_name):
    """The user's document links whose document ``role_name`` reads now, as the detail route
    selects them (``application_views.application_detail``): a condition on the query, and only the
    columns the reply and its order use, never the document's text, file or path."""
    return list(
        ApplicationDocument.objects.filter(
            application__in=own_applications(user),
            document__in=scoped_documents(role_name=role_name),
        )
        .select_related("document")
        .only("application", "kind", "linked_at", "document", "document__title")
    )


def read_meeting_links(user, role_name):
    """The user's meeting links whose meeting ``role_name`` reads now, by role and never by
    attendance (invariant 3); never the transcript."""
    return list(
        ApplicationMeeting.objects.filter(
            application__in=own_applications(user),
            meeting__in=scoped_meetings(role_name=role_name),
        )
        .select_related("meeting")
        .only("application", "linked_at", "meeting", "meeting__title", "meeting__meeting_date")
    )


# --- The reply ------------------------------------------------------------------------------------


def phone_number_entry(number):
    return {
        "phone_number_id": str(number.id),
        "e164": text(number.e164),
        "label": text(number.label),
    }


def contact_entry(contact, phone_numbers):
    return {
        "contact_id": str(contact.id),
        "name": text(contact.name),
        "organisation": text(contact.organisation),
        "role": text(contact.role),
        "email": text(contact.email),
        "phone_numbers": phone_numbers,
    }


def document_entry(link):
    """``kind`` as stored, null when blank, an unknown one included (C-12, "Addition, S2-5",
    "Ruled after the reviews")."""
    return {
        "document_id": str(link.document_id),
        "title": text(link.document.title),
        "kind": text(link.kind),
    }


def meeting_entry(link):
    return {
        "meeting_id": str(link.meeting_id),
        "title": text(link.meeting.title),
        "meeting_date": _DATE.to_representation(link.meeting.meeting_date),
    }


def application_entry(application, contacts, documents, meetings):
    """One application: the detail route's fields, in ``APPLICATION_FIELDS``' order, then its
    lists and its prep-card state."""
    return {
        "application_id": str(application.id),
        "role_title": text(application.role_title),
        "employer": text(application.employer),
        "role_type": text(application.role_type),
        "source": text(application.source),
        "source_url": text(application.source_url),
        "status": text(application.status),
        "applied_on": _DATE.to_representation(application.applied_on),
        "closes_on": _DATE.to_representation(application.closes_on),
        "next_step": text(application.next_step),
        "next_step_due": _DATE.to_representation(application.next_step_due),
        "resume_version_label": text(application.resume_version_label),
        "notes": text(application.notes),
        "created_at": _TIME.to_representation(application.created_at),
        "updated_at": _TIME.to_representation(application.updated_at),
        "contacts": contacts,
        "documents": documents,
        "meetings": meetings,
        # Null until S6-2 generates prep cards and fills it for live applications (C-12, "Addition,
        # S2-5", "Decided within the plan").
        "prep_card": None,
    }


def sync_reply(request):
    """The whole reply, from the role and the five reads. Call inside ``one_snapshot``. Each list
    is sorted once, with the detail route's key, and then shared out to its parents, so every
    parent's children stay in that order. A child whose parent is not among the rows read is left
    out; inside one snapshot there is none. Each read filters by owner in its own query, so that is
    not what keeps another user's rows out (``test_cr06_sync.py`` calls each read directly)."""
    user = request.user
    role = caller_role(request)  # once, inside the snapshot (the module docstring)
    applications = read_applications(user)
    contacts = read_contacts(user)
    phone_numbers = read_phone_numbers(user)
    document_links = read_document_links(user, role.role_name)
    meeting_links = read_meeting_links(user, role.role_name)

    numbers_of = defaultdict(list)
    for number in sorted(phone_numbers, key=phone_number_order):
        numbers_of[number.contact_id].append(phone_number_entry(number))
    contacts_of = defaultdict(list)
    for contact in sorted(contacts, key=contact_order):
        contacts_of[contact.application_id].append(contact_entry(contact, numbers_of[contact.id]))
    documents_of = defaultdict(list)
    for link in sorted(document_links, key=document_link_order):
        documents_of[link.application_id].append(document_entry(link))
    meetings_of = defaultdict(list)
    for link in sorted(meeting_links, key=meeting_link_order):
        meetings_of[link.application_id].append(meeting_entry(link))

    return [
        application_entry(
            application,
            contacts_of[application.id],
            documents_of[application.id],
            meetings_of[application.id],
        )
        for application in applications
    ]


class SyncResponse(Response):
    """The sync's 200: DRF's ``Response``, holding the request's ``SyncSlots`` until the reply has
    been handed over (the module docstring's "The slots are held until the reply has been handed
    over" and "The reply is let go at the close")."""

    def __init__(self, data, *, slots: SyncSlots, **kwargs):
        super().__init__(data, **kwargs)
        self.sync_slots = slots

    @property
    def rendered_content(self):
        """DRF's rendering; a failure releases the slots, because Django then answers its own 500
        and never closes this response."""
        try:
            return super().rendered_content
        except BaseException:
            self.sync_slots.release()
            raise

    def close(self):
        """Django's close, then: break the two reference cycles DRF made, so the reply is freed by
        reference counting once the WSGI server drops this response, and release the slots. The
        reply itself is left in place, so a test client that reads ``data`` after its close still
        can."""
        try:
            super().close()
        finally:
            context = getattr(self, "renderer_context", None) or {}
            view = context.get("view")
            if view is not None and getattr(view, "response", None) is self:
                view.response = None
            self.renderer_context = None
            self.sync_slots.release()


def slot_refusal(code):
    """The 429 for a slot that is held: ``sync_in_flight`` or ``sync_busy``, with Retry-After."""
    return Response(
        {"detail": SYNC_REFUSAL_MESSAGES[code], "code": code},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(SYNC_REFUSED_RETRY_SECONDS)},
    )


class SyncView(APIView):
    """``GET /api/sync``: every application of the token's user, in one snapshot. The module
    docstring has the rules."""

    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "sync"
    http_method_names = ["get"]

    def get(self, request):
        slots = take_sync_slots(request.user)
        if not isinstance(slots, SyncSlots):
            return slot_refusal(slots)
        # On Django's own request, so ReleaseSyncSlotsMiddleware frees them if another response
        # leaves in this one's place.
        keep_on_request(request._request, slots)
        try:
            with one_snapshot():
                reply = sync_reply(request)
            return SyncResponse(reply, slots=slots)
        except BaseException:
            slots.release()
            raise
