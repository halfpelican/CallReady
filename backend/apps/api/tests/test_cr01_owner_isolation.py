"""CallReady CR-01 (S2-2; C-13): owner only, on every route and method.

Benjamin's ruling for S2-2: any signed-in user, of either role, sees and changes only their own
applications. Someone else's application, or a contact reached through it, is 404, never 403, and
nothing in the reply lets the caller tell "exists but not yours" from "does not exist": the status
and the body are those of an id that names nothing. Each refused request changes nothing.

Three pairings, so that an Administrator gets no wider view and an Applicant cannot reach an
Administrator's rows either: an Applicant's application with an Administrator calling, an
Administrator's with an Applicant calling, and an Applicant's with another Applicant calling.
"""

import uuid

import pytest
from django.contrib.auth import get_user_model

from apps.api.tests.cr01_routes import LIST_URL, ROUTES_ON_ONE_APPLICATION, send, snapshot
from apps.applications.models import Application
from apps.applications.tests.builders import (
    link_job_ad,
    make_application,
    make_contact,
    make_phone_number,
)
from apps.core.constants import APPLICATION_APPLIED
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

NOT_FOUND = {"detail": "No Application matches the given query."}


@pytest.fixture(params=["employee-owner, administrator-calls", "administrator-owner, employee-calls",
                        "employee-owner, employee-calls"])
def owner_and_intruder(request, employee, administrator, employee_client, administrator_client):
    """(the owner, a signed-in client of a user who is not the owner)."""
    if request.param.startswith("employee-owner, administrator"):
        return employee, administrator_client
    if request.param.startswith("administrator-owner"):
        return administrator, employee_client
    from rest_framework.test import APIClient

    other = get_user_model().objects.create_user("casey.example@example.com", PASSWORD, name="Casey Example")
    client = APIClient()
    client.force_login(other)
    return employee, client


def owned_application(owner):
    application = make_application(owner, notes="The owner's note.")
    contact = make_contact(application, name="Pat Placeholder")
    make_phone_number(contact, "0491 570 156", label="mobile")
    link_job_ad(application)  # CR-02 (S2-3): Applied needs the job ad's text
    application.change_status(APPLICATION_APPLIED, changed_by=owner)
    return application, contact


@pytest.mark.parametrize("route", list(ROUTES_ON_ONE_APPLICATION))
def test_someone_elses_application_is_404_and_nothing_changes(owner_and_intruder, route):
    owner, intruder = owner_and_intruder
    application, contact = owned_application(owner)
    body = ROUTES_ON_ONE_APPLICATION[route]
    before = snapshot()

    response = send(intruder, route, application.pk, contact.pk, body=body)

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert snapshot() == before


@pytest.mark.parametrize("route", list(ROUTES_ON_ONE_APPLICATION))
def test_the_reply_is_the_same_as_for_an_id_that_names_nothing(owner_and_intruder, route):
    """Byte for byte: the status, the body and the headers a client could read."""
    owner, intruder = owner_and_intruder
    application, contact = owned_application(owner)
    body = ROUTES_ON_ONE_APPLICATION[route]

    theirs = send(intruder, route, application.pk, contact.pk, body=body)
    nothing = send(intruder, route, uuid.uuid4(), uuid.uuid4(), body=body)

    assert (theirs.status_code, theirs.content) == (nothing.status_code, nothing.content)
    assert theirs["Content-Type"] == nothing["Content-Type"]


@pytest.mark.parametrize(
    "route", ["PATCH /api/applications/{id}/contacts/{contact_id}",
              "DELETE /api/applications/{id}/contacts/{contact_id}"]
)
def test_someone_elses_contact_under_the_callers_own_application_is_404(owner_and_intruder, route):
    """The intruder owns an application of their own and names the owner's contact under it."""
    owner, intruder = owner_and_intruder
    _application, contact = owned_application(owner)
    created = intruder.post(LIST_URL, {"role_title": "Analyst", "employer": "Sample Freight Co"}, format="json")
    own_application_id = created.json()["application_id"]
    before = snapshot()

    response = send(intruder, route, own_application_id, contact.pk, body=ROUTES_ON_ONE_APPLICATION[route])

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert snapshot() == before


def test_the_list_never_holds_someone_elses_rows(owner_and_intruder):
    owner, intruder = owner_and_intruder
    owned_application(owner)
    assert intruder.get(LIST_URL).json() == []
    created = intruder.post(LIST_URL, {"role_title": "Analyst", "employer": "Sample Freight Co"}, format="json")
    assert [item["application_id"] for item in intruder.get(LIST_URL).json()] == [created.json()["application_id"]]
    assert Application.objects.get(pk=created.json()["application_id"]).owner != owner
