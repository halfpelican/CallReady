"""Shared by the CR-02 route tests (S2-3): the four link routes' addresses and every
route-and-method pair, with a body each would accept from the application's owner.

Every title and text is invented and marked synthetic; no phone number is needed here.
"""

import uuid

from apps.api.tests.cr01_routes import LIST_URL

NOT_FOUND = {"detail": "No Application matches the given query."}


def documents_url(application_id) -> str:
    return f"{LIST_URL}/{application_id}/documents"


def document_url(application_id, document_id) -> str:
    return f"{LIST_URL}/{application_id}/documents/{document_id}"


def meetings_url(application_id) -> str:
    return f"{LIST_URL}/{application_id}/meetings"


def meeting_url(application_id, meeting_id) -> str:
    return f"{LIST_URL}/{application_id}/meetings/{meeting_id}"


# Every route and method S2-3 adds, as (method, address builder). The builder takes the application
# id and the id of the document or meeting the route names, and uses what its address needs.
LINK_ROUTES = {
    "POST /api/applications/{id}/documents": ("post", lambda application_id, target_id: documents_url(application_id)),
    "DELETE /api/applications/{id}/documents/{document_id}": (
        "delete", lambda application_id, target_id: document_url(application_id, target_id)
    ),
    "POST /api/applications/{id}/meetings": ("post", lambda application_id, target_id: meetings_url(application_id)),
    "DELETE /api/applications/{id}/meetings/{meeting_id}": (
        "delete", lambda application_id, target_id: meeting_url(application_id, target_id)
    ),
}

# Whether each route names a document or a meeting.
TARGET_OF = {
    "POST /api/applications/{id}/documents": "document",
    "DELETE /api/applications/{id}/documents/{document_id}": "document",
    "POST /api/applications/{id}/meetings": "meeting",
    "DELETE /api/applications/{id}/meetings/{meeting_id}": "meeting",
}


def body_for(route, target_id):
    """A body the route accepts from the owner for a target in their scope: kind "other", which
    no lock and no slot refuses."""
    if route == "POST /api/applications/{id}/documents":
        return {"document": str(target_id), "kind": "other"}
    if route == "POST /api/applications/{id}/meetings":
        return {"meeting": str(target_id)}
    return None


def send_link(client, route, application_id=None, target_id=None, body=None):
    method, address = LINK_ROUTES[route]
    url = address(application_id or uuid.uuid4(), target_id or uuid.uuid4())
    if body is None:
        return getattr(client, method)(url)
    return getattr(client, method)(url, body, format="json")
