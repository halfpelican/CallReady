"""Shared by the CR-01 route tests (S2-2): the addresses, every route-and-method pair, and a
snapshot of every applications row, for the tests that assert a refused request changed nothing.

Names, employers and addresses are invented, and every number is one ACMA reserves for fiction,
from the phone's allow-list (the root CLAUDE.md allows no real personal data anywhere).
"""

import uuid

from apps.applications.models import (
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
    PhoneNumber,
    StatusEvent,
)

LIST_URL = "/api/applications"


def detail_url(application_id) -> str:
    return f"{LIST_URL}/{application_id}"


def status_url(application_id) -> str:
    return f"{LIST_URL}/{application_id}/status"


def contacts_url(application_id) -> str:
    return f"{LIST_URL}/{application_id}/contacts"


def contact_url(application_id, contact_id) -> str:
    return f"{LIST_URL}/{application_id}/contacts/{contact_id}"


# Every route and method S2-2 adds, as (method, address builder). The builder takes an application
# id and a contact id, and uses what its address needs.
ROUTES = {
    "GET /api/applications": ("get", lambda application_id, contact_id: LIST_URL),
    "POST /api/applications": ("post", lambda application_id, contact_id: LIST_URL),
    "GET /api/applications/{id}": ("get", lambda application_id, contact_id: detail_url(application_id)),
    "PATCH /api/applications/{id}": ("patch", lambda application_id, contact_id: detail_url(application_id)),
    "DELETE /api/applications/{id}": ("delete", lambda application_id, contact_id: detail_url(application_id)),
    "POST /api/applications/{id}/status": ("post", lambda application_id, contact_id: status_url(application_id)),
    "POST /api/applications/{id}/contacts": (
        "post", lambda application_id, contact_id: contacts_url(application_id)
    ),
    "PATCH /api/applications/{id}/contacts/{contact_id}": (
        "patch", lambda application_id, contact_id: contact_url(application_id, contact_id)
    ),
    "DELETE /api/applications/{id}/contacts/{contact_id}": (
        "delete", lambda application_id, contact_id: contact_url(application_id, contact_id)
    ),
}

# The routes that name one application, with a body each would accept from its owner, so that a
# refusal of anyone else is the owner rule and never the body.
ROUTES_ON_ONE_APPLICATION = {
    "GET /api/applications/{id}": None,
    "PATCH /api/applications/{id}": {"notes": "Written by someone else."},
    "DELETE /api/applications/{id}": None,
    "POST /api/applications/{id}/status": {"status": "Offer"},
    "POST /api/applications/{id}/contacts": {
        "name": "Casey Example", "phone_numbers": [{"number": "0491 579 212"}],
    },
    "PATCH /api/applications/{id}/contacts/{contact_id}": {
        "name": "Renamed by someone else", "phone_numbers": [],
    },
    "DELETE /api/applications/{id}/contacts/{contact_id}": None,
}


def send(client, route: str, application_id=None, contact_id=None, body=None):
    method, address = ROUTES[route]
    url = address(application_id or uuid.uuid4(), contact_id or uuid.uuid4())
    if body is None:
        return getattr(client, method)(url)
    return getattr(client, method)(url, body, format="json")


def snapshot():
    """Every applications row, as plain values, to compare before and after a request. Since S2-3
    the document and meeting links too, and since S2-3b (C-15) every document's, meeting's and
    chunk's ``visible_to_roles``, so that a refused link is shown to have narrowed nothing."""
    from apps.documents.models import ContentChunk, Document
    from apps.meetings.models import Meeting

    return (
        sorted(Application.objects.values_list(
            "id", "owner_id", "role_title", "employer", "status", "notes", "updated_at"
        )),
        sorted(Contact.objects.values_list("id", "application_id", "name", "organisation", "email")),
        sorted(PhoneNumber.objects.values_list("id", "contact_id", "e164", "label")),
        sorted(StatusEvent.objects.values_list("id", "application_id", "sequence", "to_status")),
        sorted(ApplicationDocument.objects.values_list("id", "application_id", "document_id", "kind")),
        sorted(ApplicationMeeting.objects.values_list("id", "application_id", "meeting_id")),
        sorted(Document.objects.values_list("id", "visible_to_roles")),
        sorted(Meeting.objects.values_list("id", "visible_to_roles")),
        sorted(ContentChunk.objects.values_list("id", "visible_to_roles")),
    )
