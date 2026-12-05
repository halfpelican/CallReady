"""CallReady CR-02 (S2-3): the owner rule meets the role rule (C-05, C-13; invariants 1 and 3).

An application is its owner's alone; a document or meeting stays scoped by role, read only through
the platform's ``scoped_documents`` and ``scoped_meetings`` (D-53). S2-3 built a link as a relation
that never changed who reads its target (C-14); since S2-3b a link made through the routes narrows
its target to the owner's role (C-15), which test_c15_owner_only.py tests. Most tests here set
links down with the builders, which do not narrow, so that a hidden link can be built on purpose:

- **Linking needs both**: the caller's own application, and a document or meeting in the caller's
  role scope. Either failure is one 404 with one body, the body an application id that names
  nothing gets, so an unknown id, an id outside the scope and someone else's application cannot be
  told apart.
- **A link whose target the caller's role cannot read is, to that caller, not there**: left out of
  the detail with no stub or count, not counted against the cap, and its removal the 404, so the
  link stays (a 204 would say the target still exists).
- **The one place a hidden link still shows** is the slot of a snapshot kind outside Draft, pinned
  below so that it stays a known, named disclosure (apps/api/application_views.py).

Three pairings for owner isolation, as S2-2's: an Applicant's application with an Administrator
calling, an Administrator's with an Applicant calling, and an Applicant's with another Applicant.
"""

import uuid

import datetime

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.api.application_views import TOO_MANY_DOCUMENTS_CODE, TOO_MANY_MEETINGS_CODE
from apps.api.tests.cr01_routes import detail_url, snapshot, status_url
from apps.api.tests.cr02_routes import (
    LINK_ROUTES,
    NOT_FOUND,
    TARGET_OF,
    body_for,
    document_url,
    documents_url,
    meeting_url,
    meetings_url,
    send_link,
)
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import (
    link_document_without_narrowing,
    link_job_ad,
    link_meeting_without_narrowing,
    make_application,
    make_document,
    make_meeting,
)
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_OTHER,
    APPLICATION_DOCUMENT_RESUME,
    MAXIMUM_DOCUMENTS_PER_APPLICATION,
    MAXIMUM_MEETINGS_PER_APPLICATION,
)
from apps.meetings.models import Meeting
from conftest import PASSWORD

pytestmark = pytest.mark.django_db

ADMINISTRATOR_ONLY = [ADMINISTRATOR_ROLE_NAME]


def narrow(source):
    """Narrow a document or meeting to Administrators, through the model, so the cascade
    re-stamps its chunks (invariant 2). No route changes a source's visibility after it is
    created, so this stands for a change made outside the routes."""
    source.visible_to_roles = list(ADMINISTRATOR_ONLY)
    source.save()


# --- Owner isolation, on every link route ---------------------------------------------------------


@pytest.fixture(params=["employee-owner, administrator-calls", "administrator-owner, employee-calls",
                        "employee-owner, employee-calls"])
def owner_and_intruder(request, employee, administrator, employee_client, administrator_client):
    """(the owner, a signed-in client of a user who is not the owner)."""
    if request.param.startswith("employee-owner, administrator"):
        return employee, administrator_client
    if request.param.startswith("administrator-owner"):
        return administrator, employee_client
    other = get_user_model().objects.create_user("casey.example@example.com", PASSWORD, name="Casey Example")
    client = APIClient()
    client.force_login(other)
    return employee, client


def owned_with_links(owner):
    """The owner's application linking a document and a meeting both roles read, so a refusal of
    anyone else is the owner rule and never the role rule."""
    application = make_application(owner)
    document, meeting = make_document(owner), make_meeting()
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    link_meeting_without_narrowing(application, meeting)
    unlinked_document = make_document(owner, title="Synthetic unlinked")
    unlinked_meeting = make_meeting(title="Synthetic unlinked call")
    return application, {"linked": {"document": document, "meeting": meeting},
                         "unlinked": {"document": unlinked_document, "meeting": unlinked_meeting}}


def target_for(route, targets):
    """A POST names a target not yet linked; a DELETE the linked one."""
    which = "unlinked" if route.startswith("POST") else "linked"
    return targets[which][TARGET_OF[route]]


@pytest.mark.parametrize("route", list(LINK_ROUTES))
def test_someone_elses_application_is_404_and_nothing_changes(owner_and_intruder, route):
    owner, intruder = owner_and_intruder
    application, targets = owned_with_links(owner)
    target = target_for(route, targets)
    before = snapshot()

    response = send_link(intruder, route, application.pk, target.pk, body=body_for(route, target.pk))

    assert response.status_code == 404
    assert response.json() == NOT_FOUND
    assert snapshot() == before


@pytest.mark.parametrize("route", list(LINK_ROUTES))
def test_the_reply_is_the_same_as_for_an_id_that_names_nothing(owner_and_intruder, route):
    owner, intruder = owner_and_intruder
    application, targets = owned_with_links(owner)
    target = target_for(route, targets)

    theirs = send_link(intruder, route, application.pk, target.pk, body=body_for(route, target.pk))
    nothing = send_link(intruder, route, uuid.uuid4(), target.pk, body=body_for(route, target.pk))

    assert (theirs.status_code, theirs.content) == (nothing.status_code, nothing.content)
    assert theirs["Content-Type"] == nothing["Content-Type"]


def test_someone_elses_application_detail_shows_none_of_its_links(owner_and_intruder):
    owner, intruder = owner_and_intruder
    application, targets = owned_with_links(owner)
    response = intruder.get(detail_url(application.pk))
    assert response.status_code == 404
    for target in targets["linked"].values():
        assert str(target.pk) not in response.content.decode()


def test_an_intruder_may_link_the_same_document_to_their_own_application_and_the_owner_never_sees_it(
    owner_and_intruder,
):
    """A document is not owned: anyone whose role reads it may link it. Their link is theirs, and
    neither application's detail shows the other's link.

    Since S2-3b (C-15) the intruder's link also narrows the document to the intruder's role. Where
    that role is the Administrator's and the owner's the Applicant's, the owner loses the document
    itself and their link becomes a hidden one (test_c15_owner_only.py has that case in full);
    where the intruder is an Applicant, nobody loses it."""
    owner, intruder = owner_and_intruder
    application, targets = owned_with_links(owner)
    document = targets["linked"]["document"]
    created = intruder.post("/api/applications", {"role_title": "Analyst", "employer": "Sample Freight Co"},
                            format="json")
    own_id = created.json()["application_id"]

    response = intruder.post(documents_url(own_id), {"document": str(document.pk), "kind": "job_ad"}, format="json")

    assert response.status_code == 201
    assert ApplicationDocument.objects.filter(document=document).count() == 2
    assert ApplicationDocument.objects.filter(application=application).count() == 1
    assert ApplicationDocument.objects.filter(application_id=own_id).count() == 1
    intruder_user = get_user_model().objects.select_related("role").get(pk=intruder.session["_auth_user_id"])
    document.refresh_from_db()
    assert document.visible_to_roles == [intruder_user.role.role_name]


# --- The role rule: linking -----------------------------------------------------------------------


def test_an_employee_cannot_link_an_administrator_only_document_or_meeting(employee_client, employee):
    application = make_application(employee)
    document = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    meeting = make_meeting(visible_to_roles=ADMINISTRATOR_ONLY)
    before = snapshot()

    for response in (
        employee_client.post(documents_url(application.pk), {"document": str(document.pk), "kind": "job_ad"},
                             format="json"),
        employee_client.post(meetings_url(application.pk), {"meeting": str(meeting.pk)}, format="json"),
    ):
        assert response.status_code == 404
        assert response.json() == NOT_FOUND
    assert snapshot() == before


def test_the_administrator_links_the_same_administrator_only_document_and_meeting(administrator_client, administrator):
    application = make_application(administrator)
    document = make_document(administrator, visible_to_roles=ADMINISTRATOR_ONLY)
    meeting = make_meeting(visible_to_roles=ADMINISTRATOR_ONLY)
    assert administrator_client.post(documents_url(application.pk), {"document": str(document.pk), "kind": "job_ad"},
                                     format="json").status_code == 201
    assert administrator_client.post(meetings_url(application.pk), {"meeting": str(meeting.pk)},
                                     format="json").status_code == 201


def test_one_404_body_for_every_failure_of_either_rule(employee_client, employee, administrator):
    """Unknown document, out-of-scope document, someone else's application, unknown application:
    byte for byte the same reply, for documents and for meetings."""
    mine = make_application(employee)
    theirs = make_application(administrator)
    readable = make_document(employee)
    hidden = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    readable_meeting, hidden_meeting = make_meeting(), make_meeting(visible_to_roles=ADMINISTRATOR_ONLY)

    def document_reply(application_id, document_id):
        return employee_client.post(documents_url(application_id), {"document": str(document_id), "kind": "other"},
                                    format="json")

    def meeting_reply(application_id, meeting_id):
        return employee_client.post(meetings_url(application_id), {"meeting": str(meeting_id)}, format="json")

    for reply, readable_id, hidden_id in ((document_reply, readable.pk, hidden.pk),
                                          (meeting_reply, readable_meeting.pk, hidden_meeting.pk)):
        answers = [
            reply(mine.pk, uuid.uuid4()),
            reply(mine.pk, hidden_id),
            reply(theirs.pk, readable_id),
            reply(uuid.uuid4(), readable_id),
        ]
        assert {(answer.status_code, answer.content) for answer in answers} == {
            (404, answers[0].content)
        }
        assert answers[0].json() == NOT_FOUND
    assert not ApplicationDocument.objects.exists()
    assert not ApplicationMeeting.objects.exists()


# --- The role rule: reading -----------------------------------------------------------------------


def test_a_linked_document_and_meeting_narrowed_out_of_scope_leave_the_detail(employee_client, employee):
    application = make_application(employee)
    kept = make_document(employee, title="Synthetic kept resume")
    narrowed = make_document(employee, title="Synthetic narrowed ad")
    narrowed_meeting = make_meeting(title="Synthetic narrowed call")
    link_document_without_narrowing(application, kept, APPLICATION_DOCUMENT_RESUME)
    link_document_without_narrowing(application, narrowed, APPLICATION_DOCUMENT_JOB_AD)
    link_meeting_without_narrowing(application, narrowed_meeting)
    assert len(employee_client.get(detail_url(application.pk)).json()["documents"]) == 2

    narrow(narrowed)
    narrow(narrowed_meeting)
    response = employee_client.get(detail_url(application.pk))

    body = response.json()
    assert [item["title"] for item in body["documents"]] == ["Synthetic kept resume"]
    assert body["meetings"] == []
    raw = response.content.decode()
    for trace in (str(narrowed.pk), narrowed.title, str(narrowed_meeting.pk), narrowed_meeting.title):
        assert trace not in raw
    # No stub and no count: the reply has exactly the keys an application with no hidden links has.
    bare = employee_client.get(detail_url(make_application(employee).pk)).json()
    assert set(body) == set(bare)
    # The rows are still there; only this reader does not see them.
    assert ApplicationDocument.objects.filter(document=narrowed).exists()


def test_the_scope_is_reread_on_every_request(employee_client, employee, administrator_role, employee_role):
    application = make_application(employee)
    document = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    assert employee_client.get(detail_url(application.pk)).json()["documents"] == []

    employee.role = administrator_role
    employee.save(update_fields=["role"])
    assert [item["document_id"] for item in employee_client.get(detail_url(application.pk)).json()["documents"]] == [
        str(document.pk)
    ]

    employee.role = employee_role
    employee.save(update_fields=["role"])
    assert employee_client.get(detail_url(application.pk)).json()["documents"] == []


def test_the_status_and_edit_replies_are_scoped_as_the_detail_is(employee_client, employee):
    application = make_application(employee)
    hidden = make_document(employee, visible_to_roles=ADMINISTRATOR_ONLY)
    link_document_without_narrowing(application, hidden, APPLICATION_DOCUMENT_OTHER)
    for response in (
        employee_client.patch(detail_url(application.pk), {"notes": "Edited."}, format="json"),
        employee_client.post(status_url(application.pk), {"status": "Interview"}, format="json"),
    ):
        assert response.status_code == 200
        assert response.json()["documents"] == []
        assert str(hidden.pk) not in response.content.decode()


# --- The role rule: unlinking, the cap and the slot ---------------------------------------------------


def test_unlinking_a_document_or_meeting_the_caller_cannot_read_is_404_and_the_link_stays(employee_client, employee):
    """A 204 would say the target still exists, since a deleted target's link goes with it. So the
    reply is the one for a link that does not exist, byte for byte."""
    application = make_application(employee)
    document, meeting = make_document(employee), make_meeting()
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    link_meeting_without_narrowing(application, meeting)
    narrow(document)
    narrow(meeting)
    before = snapshot()

    hidden_document = employee_client.delete(document_url(application.pk, document.pk))
    hidden_meeting = employee_client.delete(meeting_url(application.pk, meeting.pk))
    nothing = employee_client.delete(document_url(application.pk, uuid.uuid4()))

    assert hidden_document.status_code == hidden_meeting.status_code == nothing.status_code == 404
    assert hidden_document.content == hidden_meeting.content == nothing.content
    assert snapshot() == before


def test_the_administrator_unlinks_the_same_links(administrator_client, administrator):
    application = make_application(administrator)
    document = make_document(administrator, visible_to_roles=ADMINISTRATOR_ONLY)
    meeting = make_meeting(visible_to_roles=ADMINISTRATOR_ONLY)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    link_meeting_without_narrowing(application, meeting)
    assert administrator_client.delete(document_url(application.pk, document.pk)).status_code == 204
    assert administrator_client.delete(meeting_url(application.pk, meeting.pk)).status_code == 204


def test_a_hidden_meeting_link_is_not_counted_against_the_meeting_cap(employee_client, employee):
    application = make_application(employee)
    hidden = make_meeting(title="Synthetic hidden call")
    link_meeting_without_narrowing(application, hidden)
    narrow(hidden)
    meetings = Meeting.objects.bulk_create([
        Meeting(title=f"Synthetic call {number}", meeting_date=datetime.date(2026, 11, 20),
                transcript_text="SYNTHETIC.", visible_to_roles=[APPLICANT_ROLE_NAME])
        for number in range(MAXIMUM_MEETINGS_PER_APPLICATION - 1)
    ])
    ApplicationMeeting.objects.bulk_create([ApplicationMeeting(application=application, meeting=m) for m in meetings])
    # 100 rows, 99 the caller reads: one more is accepted, the 101st row.
    last = make_meeting(title="Synthetic last call")
    assert employee_client.post(meetings_url(application.pk), {"meeting": str(last.pk)},
                                format="json").status_code == 201
    over = make_meeting(title="Synthetic over call")
    refused = employee_client.post(meetings_url(application.pk), {"meeting": str(over.pk)}, format="json")
    assert refused.status_code == 409
    assert refused.json()["code"] == TOO_MANY_MEETINGS_CODE


def test_a_hidden_link_is_not_counted_against_the_cap(employee_client, employee):
    application = make_application(employee)
    hidden = make_document(employee, title="Synthetic hidden")
    link_document_without_narrowing(application, hidden, APPLICATION_DOCUMENT_OTHER)
    narrow(hidden)
    for number in range(MAXIMUM_DOCUMENTS_PER_APPLICATION - 1):
        link_document_without_narrowing(application, make_document(employee, title=f"Synthetic {number}"), APPLICATION_DOCUMENT_OTHER)
    # 50 rows, 49 the caller reads: one more is accepted, the 51st row.
    last = make_document(employee, title="Synthetic last")
    assert employee_client.post(documents_url(application.pk), {"document": str(last.pk), "kind": "other"},
                                format="json").status_code == 201
    over = make_document(employee, title="Synthetic over")
    refused = employee_client.post(documents_url(application.pk), {"document": str(over.pk), "kind": "other"},
                                   format="json")
    assert refused.status_code == 409
    assert refused.json()["code"] == TOO_MANY_DOCUMENTS_CODE


def test_in_draft_a_hidden_holder_of_a_kind_is_replaced(employee_client, employee):
    """Ruling 2 lets the owner remove a snapshot link in Draft, so linking another job ad replaces
    a hidden one, and the reply is the one an application holding none gets."""
    application = make_application(employee)
    old = link_job_ad(application, title="Synthetic old ad").document
    narrow(old)
    new = make_document(employee, title="Synthetic new ad")

    response = employee_client.post(documents_url(application.pk), {"document": str(new.pk), "kind": "job_ad"},
                                    format="json")

    assert response.status_code == 201
    assert list(application.document_links.values_list("document_id", flat=True)) == [new.pk]


def test_outside_draft_a_hidden_holder_still_holds_its_slot(employee_client, employee):
    """The one disclosure left, pinned so it stays known: outside Draft the hidden job ad is locked
    and keeps its place, so a second job ad is the 409 a visible holder gets while the detail shows
    no job ad. It reaches only the owner, about a document they linked themselves."""
    application = make_application(employee)
    old = link_job_ad(application, title="Synthetic old ad").document
    application.change_status(APPLICATION_APPLIED, changed_by=employee)
    narrow(old)
    new = make_document(employee, title="Synthetic new ad")
    assert employee_client.get(detail_url(application.pk)).json()["documents"] == []
    before = snapshot()

    response = employee_client.post(documents_url(application.pk), {"document": str(new.pk), "kind": "job_ad"},
                                    format="json")

    assert response.status_code == 409
    assert response.json()["code"] == "job_ad_already_linked"
    assert snapshot() == before


def test_a_hidden_holder_is_not_replaced_for_another_kind(employee_client, employee):
    application = make_application(employee)
    old = link_job_ad(application, title="Synthetic old ad").document
    narrow(old)
    resume = make_document(employee, title="Synthetic resume")
    assert employee_client.post(documents_url(application.pk), {"document": str(resume.pk), "kind": "resume"},
                                format="json").status_code == 201
    assert ApplicationDocument.objects.filter(document=old, kind=APPLICATION_DOCUMENT_JOB_AD).exists()
