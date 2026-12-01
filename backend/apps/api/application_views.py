"""CallReady's applications routes (CR-01, S2-2; C-13): applications, their status and their
contacts. The contract is ``docs/api-contract.md``, "CallReady — CR-01 applications", and the
serializers are ``apps/api/application_serializers.py``, which says why both live apart from the
platform's ``views.py`` and ``serializers.py``.

**A session and nothing more, from either role** (Benjamin's ruling for S2-2). Every view names
``IsAuthenticated`` as its permission (invariant 4: 401 without a valid session); no permission
code is added, because writing one's own applications is not a privileged action.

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
409; the ``code`` is added, as S2-2's brief asks for one, which FR-16's reply does not carry.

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
"""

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
    StatusChangeSerializer,
)
from apps.applications.models import Application, Contact
from apps.core.constants import (
    MAXIMUM_APPLICATIONS_PER_OWNER,
    MAXIMUM_CONTACTS_PER_APPLICATION,
    MAXIMUM_STATUS_EVENTS_PER_APPLICATION,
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


def application_detail(request, pk):
    """The application as the detail route returns it, its contacts, numbers and history read in
    three more queries rather than one per row."""
    application = (
        own_applications(request.user)
        .prefetch_related("contacts__phone_numbers", "status_events")
        .filter(pk=pk)
        .first()
    )
    if application is None:
        raise Http404(APPLICATION_NOT_FOUND_MESSAGE)
    return ApplicationDetailSerializer(application).data


def contact_reply(contact):
    return ContactSerializer(Contact.objects.prefetch_related("phone_numbers").get(pk=contact.pk)).data


def limit_reached(message, code):
    """A count cap's refusal: 409, as FR-16 refuses its 201st action item, with a code."""
    return Response({"detail": message, "code": code}, status=status.HTTP_409_CONFLICT)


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
        application = serializer.save(owner=request.user)  # writes the first event too
        return Response(application_detail(request, application.pk), status=status.HTTP_201_CREATED)


class ApplicationDetailView(ApplicationWriteView):
    """``GET``, ``PATCH`` and ``DELETE /api/applications/{id}``.

    PATCH edits any field but ``status``. A body with a ``status`` key is refused with
    ``STATUS_ROUTE_CODE``, under the lock and before anything else is read from it, and nothing is
    saved. The edit is saved with ``update_fields`` that leave ``status`` out
    (``ApplicationEditSerializer``). DELETE removes the application with its contacts, their
    numbers and its status events.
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
            application.change_status(serializer.validated_data["status"], changed_by=request.user)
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
