"""CallReady CR-01 (S2-2; C-13): ``POST /api/applications/{id}/status``, from both roles.

The one route that changes a status, through ``Application.change_status()`` only: one event per
change, from the stored status to the new one, by the caller, numbered one past the last; a status
already stored is a success that writes nothing. Signed out it is 401
(test_cr01_applications.py), and on someone else's application 404
(test_cr01_owner_isolation.py).

Since CR-02 (S2-3) a change to Applied needs a linked job ad with text, so each test here that
changes to Applied links one first (``link_job_ad``). The refusal without one is
test_cr02_applied.py's.
"""

import pytest

from apps.api.application_serializers import NOT_A_CHOICE_MESSAGE
from apps.api.application_views import TOO_MANY_STATUS_CHANGES_CODE, TOO_MANY_STATUS_CHANGES_MESSAGE
from apps.api.tests.cr01_routes import detail_url, snapshot, status_url
from apps.applications.models import Application, StatusEvent
from apps.applications.tests.builders import link_job_ad, make_application
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_CLOSED,
    APPLICATION_CONTACTED,
    APPLICATION_DRAFT,
    APPLICATION_INTERVIEW,
    APPLICATION_REJECTED,
    MAXIMUM_STATUS_EVENTS_PER_APPLICATION,
)

pytestmark = pytest.mark.django_db


def history(application):
    return list(application.status_events.values_list("sequence", "from_status", "to_status", "changed_by"))


def test_a_change_writes_the_status_and_exactly_one_event_by_the_caller(session_client):
    user = session_client.user
    application = make_application(user)
    link_job_ad(application)

    response = session_client.client.post(status_url(application.pk), {"status": APPLICATION_APPLIED},
                                          format="json")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == APPLICATION_APPLIED
    assert [(event["sequence"], event["from_status"], event["to_status"]) for event in body["status_events"]] == [
        (1, "", APPLICATION_DRAFT),
        (2, APPLICATION_DRAFT, APPLICATION_APPLIED),
    ]
    assert Application.objects.get(pk=application.pk).status == APPLICATION_APPLIED
    assert history(application) == [
        (1, "", APPLICATION_DRAFT, user.pk),
        (2, APPLICATION_DRAFT, APPLICATION_APPLIED, user.pk),
    ]
    new_event = StatusEvent.objects.get(application=application, sequence=2)
    assert new_event.changed_at == Application.objects.get(pk=application.pk).updated_at


def test_successive_changes_take_the_next_number_each(session_client):
    user = session_client.user
    application = make_application(user)
    link_job_ad(application)
    path = [APPLICATION_APPLIED, APPLICATION_CONTACTED, APPLICATION_INTERVIEW, APPLICATION_REJECTED,
            APPLICATION_APPLIED, APPLICATION_CLOSED]
    for status in path:
        assert session_client.client.post(status_url(application.pk), {"status": status},
                                          format="json").status_code == 200
    assert [row[0] for row in history(application)] == list(range(1, len(path) + 2))
    assert [row[2] for row in history(application)] == [APPLICATION_DRAFT, *path]


def test_the_status_already_stored_is_a_success_that_writes_nothing(session_client):
    application = make_application(session_client.user, status=APPLICATION_INTERVIEW)
    before = snapshot()

    response = session_client.client.post(status_url(application.pk), {"status": APPLICATION_INTERVIEW},
                                          format="json")

    assert response.status_code == 200
    assert response.json()["status"] == APPLICATION_INTERVIEW
    assert len(response.json()["status_events"]) == 1
    assert snapshot() == before
    # And no number was taken: the next real change is 2.
    session_client.client.post(status_url(application.pk), {"status": APPLICATION_CLOSED}, format="json")
    assert [row[0] for row in history(application)] == [1, 2]


@pytest.mark.parametrize(
    "body",
    [{}, {"status": "Hired"}, {"status": "applied"}, {"status": None}, {"status": ""}, {"state": "Applied"}],
    ids=["no status", "unknown status", "wrong case", "null", "blank", "misnamed key"],
)
def test_a_status_outside_the_vocabulary_is_refused_and_nothing_is_written(session_client, body):
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(status_url(application.pk), body, format="json")
    assert response.status_code == 400
    assert set(response.json()) == {"status"}
    assert snapshot() == before


def test_a_lone_surrogate_in_the_status_is_refused_without_repeating_it(session_client):
    """DRF's own choice refusal repeats the value sent, which the reply cannot encode when it holds
    a lone surrogate: a 500 until the requirements audit of S2-2. Sent as raw JSON."""
    application = make_application(session_client.user)
    before = snapshot()
    response = session_client.client.post(
        status_url(application.pk), data='{"status": "Applied\\ud800"}', content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json() == {"status": [NOT_A_CHOICE_MESSAGE]}
    assert snapshot() == before


# --- The cap on an application's status history (Benjamin's ruling, S2-2 review round two) ------


def with_history_of(user, events):
    """An application holding ``events`` status events, the first written on create, the rest set
    down directly, Draft and Applied in turn, ending on Draft, the status it is stored with."""
    application = make_application(user)
    StatusEvent.objects.bulk_create([
        StatusEvent(application=application, sequence=sequence,
                    from_status=APPLICATION_DRAFT if sequence % 2 == 0 else APPLICATION_APPLIED,
                    to_status=APPLICATION_APPLIED if sequence % 2 == 0 else APPLICATION_DRAFT)
        for sequence in range(2, events + 1)
    ])
    assert application.status_events.count() == events
    return application


def test_the_change_that_makes_the_last_event_is_accepted_and_the_next_is_refused(session_client):
    """The first event counts: an application holding 199 takes one more change, the 200th, and
    the next is refused with the 409, nothing written and the status left as it was."""
    application = with_history_of(session_client.user, MAXIMUM_STATUS_EVENTS_PER_APPLICATION - 1)

    accepted = session_client.client.post(status_url(application.pk), {"status": APPLICATION_INTERVIEW},
                                          format="json")
    assert accepted.status_code == 200
    assert accepted.json()["status_events"][-1]["sequence"] == MAXIMUM_STATUS_EVENTS_PER_APPLICATION

    before = snapshot()
    refused = session_client.client.post(status_url(application.pk), {"status": APPLICATION_CLOSED},
                                         format="json")
    assert refused.status_code == 409
    assert refused.json() == {"detail": TOO_MANY_STATUS_CHANGES_MESSAGE, "code": TOO_MANY_STATUS_CHANGES_CODE}
    assert snapshot() == before
    assert Application.objects.get(pk=application.pk).status == APPLICATION_INTERVIEW


@pytest.mark.parametrize("body", [{"status": APPLICATION_DRAFT}, {"status": "Hired"}, {}],
                         ids=["the status already stored", "an invalid status", "no status"])
def test_a_full_history_refuses_every_body_with_the_409(session_client, body):
    """Checked before the body is read, as the contact cap is: the status already stored, which
    would write nothing, and an invalid body, which would be a 400, are the 409 too."""
    application = with_history_of(session_client.user, MAXIMUM_STATUS_EVENTS_PER_APPLICATION)
    before = snapshot()
    response = session_client.client.post(status_url(application.pk), body, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == TOO_MANY_STATUS_CHANGES_CODE
    assert snapshot() == before


def test_another_application_is_not_counted_against_a_full_one(session_client):
    with_history_of(session_client.user, MAXIMUM_STATUS_EVENTS_PER_APPLICATION)
    other = make_application(session_client.user, employer="Sample Freight Co")
    link_job_ad(other)
    response = session_client.client.post(status_url(other.pk), {"status": APPLICATION_APPLIED}, format="json")
    assert response.status_code == 200
    assert history(other)[-1][:3] == (2, APPLICATION_DRAFT, APPLICATION_APPLIED)


def test_someone_elses_full_application_is_404_not_409(session_client, employee, administrator):
    """The owner rule comes first: the cap says nothing about an application the caller cannot
    reach."""
    someone_else = administrator if session_client.user == employee else employee
    theirs = with_history_of(someone_else, MAXIMUM_STATUS_EVENTS_PER_APPLICATION)
    before = snapshot()
    response = session_client.client.post(status_url(theirs.pk), {"status": APPLICATION_APPLIED}, format="json")
    assert response.status_code == 404
    assert response.json() == {"detail": "No Application matches the given query."}
    assert snapshot() == before


def test_the_reply_is_the_application_as_the_detail_route_returns_it(session_client):
    application = make_application(session_client.user)
    link_job_ad(application)
    reply = session_client.client.post(status_url(application.pk), {"status": APPLICATION_APPLIED},
                                       format="json").json()
    assert reply == session_client.client.get(detail_url(application.pk)).json()
