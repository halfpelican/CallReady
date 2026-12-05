"""CallReady CR-02 (S2-3): "Marking an application Applied requires the job ad text", on the two
routes that set a status, from both roles.

``POST /api/applications/{id}/status`` with Applied, from any other status, answers
``409 {"detail", "code": "job_ad_required"}`` unless the application links a job ad, a document of
kind ``job_ad`` the caller's role reads, whose stored extracted text is not blank (Benjamin's
ruling 1). ``POST /api/applications`` with Applied answers ``400`` with the same code: a new
application links nothing. Nothing is written either way. Every other status is reached without an
ad (ruling 4). The model's rule is apps/applications/tests/test_snapshot.py's.
"""

import pytest

from apps.api.application_views import (
    JOB_AD_REQUIRED_CREATE_MESSAGE,
    JOB_AD_REQUIRED_STATUS_MESSAGE,
    TOO_MANY_STATUS_CHANGES_CODE,
)
from apps.api.tests.cr01_routes import LIST_URL, snapshot, status_url
from apps.applications.models import Application, StatusEvent
from apps.applications.tests.builders import (
    EMPLOYER,
    ROLE_TITLE,
    link_document_without_narrowing,
    link_job_ad,
    make_application,
    make_document,
)
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_OTHER,
    APPLICATION_DRAFT,
    APPLICATION_STATUS_VALUES,
    DOCUMENT_EXTRACTION_FAILED,
    MAXIMUM_STATUS_EVENTS_PER_APPLICATION,
)

pytestmark = pytest.mark.django_db

JOB_AD_REQUIRED = {"detail": JOB_AD_REQUIRED_STATUS_MESSAGE, "code": "job_ad_required"}


def mark_applied(client, application):
    return client.post(status_url(application.pk), {"status": APPLICATION_APPLIED}, format="json")


# --- POST /api/applications/{id}/status --------------------------------------------------------------


def test_applied_with_a_job_ad_and_its_text_is_a_change_like_any_other(session_client):
    application = make_application(session_client.user)
    link_job_ad(application)

    response = mark_applied(session_client.client, application)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == APPLICATION_APPLIED
    assert [(event["from_status"], event["to_status"]) for event in body["status_events"]][-1] == (
        APPLICATION_DRAFT, APPLICATION_APPLIED
    )
    assert [document["kind"] for document in body["documents"]] == ["job_ad"]


@pytest.mark.parametrize(
    "setup",
    ["no document linked", "the ad has no stored text", "the ad's text is blank",
     "the document is linked as another kind"],
)
def test_applied_without_the_job_ad_text_is_409_and_nothing_is_written(session_client, setup):
    user = session_client.user
    application = make_application(user)
    if setup == "the ad has no stored text":
        link_job_ad(application, text=None, status=DOCUMENT_EXTRACTION_FAILED)
    elif setup == "the ad's text is blank":
        link_job_ad(application, text="   \n  ")
    elif setup == "the document is linked as another kind":
        link_document_without_narrowing(application, make_document(user), APPLICATION_DOCUMENT_OTHER)
    before = snapshot()

    response = mark_applied(session_client.client, application)

    assert response.status_code == 409
    assert response.json() == JOB_AD_REQUIRED
    assert snapshot() == before


def test_an_ad_outside_the_callers_scope_is_answered_as_no_ad_at_all(employee_client, employee):
    """Invariant 1: an Applicant owner whose job ad is Administrator-only gets the reply an
    application with no ad gets, byte for byte, so the reply does not say the ad exists."""
    hidden = make_application(employee)
    link_job_ad(hidden, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    bare = make_application(employee, employer="Sample Freight Co")
    before = snapshot()

    refused = mark_applied(employee_client, hidden)
    nothing = mark_applied(employee_client, bare)

    assert refused.status_code == nothing.status_code == 409
    assert refused.content == nothing.content
    assert snapshot() == before


def test_an_administrator_owner_reads_an_administrator_only_ad(administrator_client, administrator):
    application = make_application(administrator)
    link_job_ad(application, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    assert mark_applied(administrator_client, application).status_code == 200


def test_an_ad_narrowed_out_of_scope_stops_counting(employee_client, employee):
    application = make_application(employee)
    ad = link_job_ad(application).document
    ad.visible_to_roles = [ADMINISTRATOR_ROLE_NAME]
    ad.save()
    assert mark_applied(employee_client, application).status_code == 409


def test_applied_already_stored_is_the_200_that_writes_nothing_even_with_no_ad(session_client):
    """Reached by a bypass here; the route never refuses the status already stored."""
    application = make_application(session_client.user)
    Application.objects.filter(pk=application.pk).update(status=APPLICATION_APPLIED)
    before = snapshot()
    response = mark_applied(session_client.client, application)
    assert response.status_code == 200
    assert snapshot() == before


@pytest.mark.parametrize("status", [s for s in APPLICATION_STATUS_VALUES if s not in (APPLICATION_APPLIED, APPLICATION_DRAFT)])
def test_every_other_status_is_reached_without_an_ad(session_client, status):
    application = make_application(session_client.user)
    response = session_client.client.post(status_url(application.pk), {"status": status}, format="json")
    assert response.status_code == 200
    assert response.json()["status"] == status


def test_the_full_history_409_comes_before_the_ad_rule(session_client):
    application = make_application(session_client.user)
    StatusEvent.objects.bulk_create([
        StatusEvent(application=application, sequence=sequence, from_status=APPLICATION_DRAFT,
                    to_status=APPLICATION_DRAFT)
        for sequence in range(2, MAXIMUM_STATUS_EVENTS_PER_APPLICATION + 1)
    ])
    response = mark_applied(session_client.client, application)
    assert response.status_code == 409
    assert response.json()["code"] == TOO_MANY_STATUS_CHANGES_CODE


def test_an_invalid_body_is_the_400_before_the_ad_rule(session_client):
    application = make_application(session_client.user)
    response = session_client.client.post(status_url(application.pk), {"status": "applied"}, format="json")
    assert response.status_code == 400
    assert set(response.json()) == {"status"}


def test_someone_elses_application_is_404_before_the_ad_rule(session_client, employee, administrator):
    someone_else = administrator if session_client.user == employee else employee
    theirs = make_application(someone_else)
    response = mark_applied(session_client.client, theirs)
    assert response.status_code == 404
    assert response.json() == {"detail": "No Application matches the given query."}


def test_an_ad_lost_between_the_routes_check_and_the_models_is_409_not_500(session_client, monkeypatch):
    """The route checks the rule, then change_status() checks it again under the same lock. Between
    the two someone else can delete, narrow or reprocess the ad, since nothing locks the document,
    and the model's refusal is answered with the same 409. Forced here by an ad that is there for
    the first read and gone for the second."""
    application = make_application(session_client.user)
    link_job_ad(application)
    answers = iter([True, False])
    monkeypatch.setattr(Application, "has_job_ad_text", lambda self: next(answers))
    before = snapshot()

    response = mark_applied(session_client.client, application)

    assert response.status_code == 409
    assert response.json() == JOB_AD_REQUIRED
    assert snapshot() == before


# --- POST /api/applications --------------------------------------------------------------------------


def test_an_application_cannot_be_created_as_applied(session_client):
    response = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, "status": APPLICATION_APPLIED}, format="json"
    )
    assert response.status_code == 400
    assert response.json() == {"detail": JOB_AD_REQUIRED_CREATE_MESSAGE, "code": "job_ad_required"}
    assert not Application.objects.exists()
    assert not StatusEvent.objects.exists()


def test_a_field_refused_is_reported_before_the_applied_rule(session_client):
    response = session_client.client.post(
        LIST_URL, {"employer": EMPLOYER, "status": APPLICATION_APPLIED}, format="json"
    )
    assert response.status_code == 400
    assert set(response.json()) == {"role_title"}
    assert not Application.objects.exists()


@pytest.mark.parametrize("status", [s for s in APPLICATION_STATUS_VALUES if s != APPLICATION_APPLIED])
def test_every_other_status_may_be_created(session_client, status):
    response = session_client.client.post(
        LIST_URL, {"role_title": ROLE_TITLE, "employer": EMPLOYER, "status": status}, format="json"
    )
    assert response.status_code == 201
    assert response.json()["status"] == status
