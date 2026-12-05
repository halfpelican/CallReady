"""CallReady CR-06 (S2-5; C-12, "Addition, S2-5"): the phone's sync, ``GET /api/sync``.

- **Token reach** (C-02, rulings 2 and 3): a live token from either role is the 200. No credentials,
  a session alone included, is DRF's 401 for a request without credentials. A token that is
  malformed, revoked, idle too long, too old or issued under an earlier password is the other 401,
  the one body for every token that is not live. Beside a token, a session is never read.
- **Owner only, from both roles** (C-13, C-15): each token returns its own user's applications and
  nothing of anyone else's, an Administrator's included. Each of the five reads, called directly,
  returns the caller's rows alone and sends one query whose SQL compares the applications table's
  owner column with the caller's id, so the owner rule is applied in the database, not afterwards.
- **Linked titles** (C-12, "Addition, S2-5", ruling 2; C-14, C-15): a linked document or meeting the
  role reads now is sent with exactly three fields; one it does not read leaves no trace; each link
  read's one query tests ``visible_to_roles`` against the role's scope, so the hidden link is left
  out in the database; and a role changed between two syncs decides the second. A link whose kind
  is blank or unknown is tolerated and sorts after the four kinds ("Ruled after the reviews").
- **What is never sent**, by exact keys at every level and by a recursive scan for forbidden keys
  and values; **null, never ``""``**, at every depth (C-13).
- **Order and vocabulary**: the list route's order and the detail route's, ties included, and the
  detail route's names and formats for every value both send.
- **A fixed number of queries; the ``sync`` rate, and a 405 spending it; only GET; never cached; an
  empty account.**
- **The snapshot, as far as these tests can show it**: the configuration it rests on, what the
  route does inside the test runner's transaction, and the 500 it gives with ATOMIC_REQUESTS turned
  on or inside another transaction. ``test_cr06_sync_snapshot.py`` shows the snapshot itself, with
  ``transaction=True``.

Every name, employer, address and title is invented, and every number is one the phone's fiction
allow-list holds (``AcmaFictionNumbers.kt``); a test below checks each one.
"""

import datetime
import re
import uuid
from typing import NamedTuple

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.api import application_sync
from apps.api.application_serializers import APPLICATION_FIELDS
from apps.api.tests.cr01_routes import detail_url
from apps.api.tests.cr06_routes import REVOKE_URL, SYNC_URL, bearer, make_token, token_client
from apps.api.tests.test_never_cache import assert_never_cached
from apps.applications.device_tokens import DEVICE_TOKEN_REFUSED_MESSAGE, password_fingerprint
from apps.applications.models import (
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
    DeviceToken,
    PhoneNumber,
)
from apps.applications.phone_numbers import normalise_phone_number
from apps.applications.tests.builders import (
    JOB_AD_TEXT,
    link_document_without_narrowing,
    link_documents_of_known_and_strange_kinds,
    link_meeting_without_narrowing,
    make_application,
    make_contact,
    make_document,
    make_meeting,
    make_phone_number,
)
from apps.applications.tests.test_phone_number_cases import phones_allow_list
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_CONTACTED,
    APPLICATION_DOCUMENT_COVER_LETTER,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_OTHER,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_SOURCE_SEEK,
    DEVICE_TOKEN_IDLE_LIFETIME,
    DEVICE_TOKEN_MAXIMUM_LIFETIME,
    SYNC_THROTTLE_RATE,
)
from conftest import PASSWORD

User = get_user_model()

pytestmark = pytest.mark.django_db

NOT_PROVIDED = {"detail": "Authentication credentials were not provided."}
REFUSED = {"detail": DEVICE_TOKEN_REFUSED_MESSAGE}
ADMINISTRATOR_ONLY = [ADMINISTRATOR_ROLE_NAME]
EMPLOYEE_SCOPE = [APPLICANT_ROLE_NAME]  # read by Applicants and, since D-66, Administrators
SYNC_LIMIT = ScopedRateThrottle().parse_rate(SYNC_THROTTLE_RATE)[0]

# Exactly the keys at each level of the reply. Anything else, at any depth, fails.
APPLICATION_KEYS = {*APPLICATION_FIELDS, "contacts", "documents", "meetings", "prep_card"}
CONTACT_KEYS = {"contact_id", "name", "organisation", "role", "email", "phone_numbers"}
NUMBER_KEYS = {"phone_number_id", "e164", "label"}
DOCUMENT_KEYS = {"document_id", "title", "kind"}
MEETING_KEYS = {"meeting_id", "title", "meeting_date"}

# Keys that must never appear at any depth: the owner and every user reference, the status history,
# a document's or meeting's content, file and visibility, and anything of a device token.
FORBIDDEN_KEYS = {
    "owner", "owner_id", "user", "user_id", "uploaded_by", "uploaded_by_id", "changed_by",
    "status_events", "status_event_id", "from_status", "to_status", "changed_at",
    "extracted_text", "extracted_content", "file_path", "file_name", "content_hash",
    "visible_to_roles", "transcript_text", "transcript", "summary", "attendees",
    "token", "token_hash", "password", "password_fingerprint", "device", "devices",
}

# Every number this file types, each on the allow-list (test_every_number_here_is_a_fiction_number).
MOBILE = "0491 570 156"
SECOND_MOBILE = "0491 570 157"
LANDLINE = "(03) 7010 2481"
SWITCHBOARD = "(02) 5550 3170"
OWNER_NUMBERS = {
    "employee": "0491 570 006",
    "administrator": "0491 570 110",
    "second administrator": "0491 570 313",
    "second employee": "0491 571 266",
}
NUMBERS_TYPED = [MOBILE, SECOND_MOBILE, LANDLINE, SWITCHBOARD, *OWNER_NUMBERS.values()]


def sync(token, client=None, **extra):
    return (client or token_client(token)).get(SYNC_URL, **extra)


def synced(user):
    """The 200 body of a sync with a fresh token of ``user``'s."""
    _, token = make_token(user)
    response = sync(token)
    assert response.status_code == 200, response.content
    return response.json()


def walk(value, path="$"):
    """Every ``(path, key, item)`` of a JSON value, depth first; a list's items have no key."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield path, key, item
            yield from walk(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield f"{path}[{index}]", None, item
            yield from walk(item, f"{path}[{index}]")


def assert_refused(response, body=REFUSED):
    assert response.status_code == 401, response.content
    assert response["WWW-Authenticate"] == "Bearer"
    assert response.json() == body


def full_application(owner, **fields):
    """An application with every field filled, a contact with two numbers, and a document and a
    meeting both roles read, linked without narrowing so their visibility is the test's."""
    values = {
        "role_type": "Graduate", "source": APPLICATION_SOURCE_SEEK,
        "source_url": "https://jobs.example.com/listing/12345", "applied_on": datetime.date(2026, 11, 20),
        "closes_on": datetime.date(2026, 12, 12), "next_step": "Phone screen with the recruiter.",
        "next_step_due": datetime.date(2026, 12, 5), "resume_version_label": "Graduate v3",
        "notes": "SYNTHETIC NOTE: asked about start dates.",
    }
    values.update(fields)
    application = make_application(owner, **values)
    application.change_status(APPLICATION_CONTACTED, changed_by=owner)
    contact = make_contact(application)
    make_phone_number(contact, MOBILE, label="mobile")
    make_phone_number(contact, LANDLINE, label="desk")
    document = make_document(owner, visible_to_roles=EMPLOYEE_SCOPE)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_JOB_AD)
    meeting = make_meeting(visible_to_roles=EMPLOYEE_SCOPE)
    link_meeting_without_narrowing(application, meeting)
    return application


# --- Token reach (C-02, rulings 2 and 3) ---------------------------------------------------------


def test_a_live_token_from_either_role_is_the_200_with_its_users_applications(session_client):
    application = full_application(session_client.user)
    _, token = make_token(session_client.user)

    response = sync(token)

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert [entry["application_id"] for entry in response.json()] == [str(application.pk)]


def test_no_credentials_is_the_401_naming_the_bearer_scheme(employee):
    make_application(employee)
    assert_refused(APIClient().get(SYNC_URL), NOT_PROVIDED)


@pytest.mark.parametrize(
    "value",
    ["A" * 43, "not-a-token", "", "x" * 44],
    ids=["unknown", "malformed", "no value", "too long"],
)
def test_a_bearer_value_that_is_not_a_token_is_the_one_401(employee, value):
    make_application(employee)
    assert_refused(APIClient().get(SYNC_URL, HTTP_AUTHORIZATION=f"Bearer {value}"))


def test_a_revoked_token_is_the_one_401(session_client):
    make_application(session_client.user)
    device, token = make_token(session_client.user)
    assert sync(token).status_code == 200
    device.delete()
    assert_refused(sync(token))


def test_a_token_the_phone_signed_out_with_is_the_one_401(session_client):
    _, token = make_token(session_client.user)
    assert token_client(token).post(REVOKE_URL).status_code == 204
    assert_refused(sync(token))


def test_a_token_idle_for_90_days_is_the_one_401_and_one_idle_a_day_less_works(session_client):
    """Ruling 4. ``make_token(age=...)`` sets both of a token's times that far back, so here the idle
    rule decides: both tokens are far younger than 365 days."""
    make_application(session_client.user)
    _, idle = make_token(session_client.user, age=DEVICE_TOKEN_IDLE_LIFETIME)
    _, nearly_idle = make_token(session_client.user, age=DEVICE_TOKEN_IDLE_LIFETIME - datetime.timedelta(days=1))
    assert_refused(sync(idle))
    assert sync(nearly_idle).status_code == 200


def test_a_token_365_days_old_is_the_one_401_however_recently_it_was_used(session_client):
    """Ruling 5. Each token's last use is moved to two days ago, as test_cr06_device_tokens.py does,
    so the idle rule passes both and only the token's age decides: 365 days old is refused, a day
    younger is the 200."""
    make_application(session_client.user)
    too_old, too_old_token = make_token(session_client.user, age=DEVICE_TOKEN_MAXIMUM_LIFETIME)
    nearly, nearly_token = make_token(
        session_client.user, age=DEVICE_TOKEN_MAXIMUM_LIFETIME - datetime.timedelta(days=1)
    )
    DeviceToken.objects.filter(pk__in=[too_old.pk, nearly.pk]).update(
        last_used_at=timezone.now() - datetime.timedelta(days=2)
    )
    assert_refused(sync(too_old_token))
    assert sync(nearly_token).status_code == 200


def test_a_token_issued_before_a_password_change_is_the_one_401(session_client):
    user = session_client.user
    make_application(user)
    _, token = make_token(user)
    response = session_client.client.post(
        "/api/auth/change-password",
        {"current_password": PASSWORD, "new_password": "Fresh-Lantern-42-Orbit"}, format="json",
    )
    assert response.status_code == 200
    assert_refused(sync(token))


def test_a_signed_in_session_without_a_token_is_refused(session_client):
    """The session's own user, with an application of their own: the reply is still the 401 a
    request with no credentials gets, and says nothing of the application."""
    application = make_application(session_client.user, role_title="Session-only analyst")
    response = session_client.client.get(SYNC_URL)
    assert_refused(response, NOT_PROVIDED)
    assert str(application.pk) not in response.content.decode()


def test_a_session_beside_a_token_is_never_read(employee, administrator):
    """The session is the Applicant's, the token the Administrator's: the reply is the token's
    user's, so no route can be reached with a session through this one."""
    employees = make_application(employee, role_title="Employee's own")
    administrators = make_application(administrator, role_title="Administrator's own")
    _, token = make_token(administrator)
    client = APIClient()
    client.force_login(employee)

    body = sync(token, client=client, **bearer(token)).json()

    assert [entry["application_id"] for entry in body] == [str(administrators.pk)]
    assert str(employees.pk) not in str(body)


@pytest.mark.parametrize(
    "send",
    [
        lambda token: APIClient().get(f"{SYNC_URL}?token={token}"),
        lambda token: APIClient().get(SYNC_URL, HTTP_AUTHORIZATION=f"Token {token}"),
        lambda token: APIClient().get(SYNC_URL, HTTP_X_DEVICE_TOKEN=token),
    ],
    ids=["query string", "another scheme", "another header"],
)
def test_a_token_sent_any_other_way_is_not_read(employee, send):
    _, token = make_token(employee)
    assert_refused(send(token), NOT_PROVIDED)


# --- Owner only, from both roles (C-13, C-15) ----------------------------------------------------


class Owned(NamedTuple):
    user: object
    application: Application
    contact: Contact
    number: PhoneNumber
    document_link: ApplicationDocument
    meeting_link: ApplicationMeeting


@pytest.fixture
def four_owners(employee, administrator, administrator_role):
    """Two users of each role, each owning one application with a contact, a number, and a linked
    document and meeting of its own. Every document and meeting is in the Applicant role's scope, so
    every role reads all of them and only the owner rule tells one owner's rows from another's."""
    users = {
        "employee": employee,
        "administrator": administrator,
        "second administrator": User.objects.create_user(
            "second.admin@example.com", PASSWORD, name="Sam Second", role=administrator_role
        ),
        "second employee": User.objects.create_user(
            "casey.example@example.com", PASSWORD, name="Casey Example"
        ),
    }
    owned = {}
    for who, user in users.items():
        application = make_application(user, role_title=f"Role of the {who}")
        contact = make_contact(application, name=f"Recruiter of the {who}")
        number = make_phone_number(contact, OWNER_NUMBERS[who])
        document_link = link_document_without_narrowing(
            application, make_document(user, title=f"Synthetic resume of the {who}", visible_to_roles=EMPLOYEE_SCOPE),
            APPLICATION_DOCUMENT_RESUME,
        )
        meeting_link = link_meeting_without_narrowing(
            application, make_meeting(title=f"Synthetic call of the {who}", visible_to_roles=EMPLOYEE_SCOPE)
        )
        owned[who] = Owned(user, application, contact, number, document_link, meeting_link)
    return owned


@pytest.mark.parametrize("who", list(OWNER_NUMBERS))
def test_a_token_returns_its_own_users_applications_and_nothing_of_anyone_elses(four_owners, who):
    mine = four_owners[who]
    _, token = make_token(mine.user)

    response = sync(token)

    assert response.status_code == 200
    [entry] = response.json()
    assert entry["application_id"] == str(mine.application.pk)
    assert [c["contact_id"] for c in entry["contacts"]] == [str(mine.contact.pk)]
    assert [n["phone_number_id"] for n in entry["contacts"][0]["phone_numbers"]] == [str(mine.number.pk)]
    assert [d["document_id"] for d in entry["documents"]] == [str(mine.document_link.document_id)]
    assert [m["meeting_id"] for m in entry["meetings"]] == [str(mine.meeting_link.meeting_id)]
    raw = response.content.decode()
    for other, theirs in four_owners.items():
        if other == who:
            continue
        for trace in (str(theirs.application.pk), theirs.application.role_title, str(theirs.contact.pk),
                      theirs.contact.name, str(theirs.number.pk), theirs.number.e164,
                      str(theirs.document_link.document_id), theirs.document_link.document.title,
                      str(theirs.meeting_link.meeting_id), theirs.meeting_link.meeting.title):
            assert trace not in raw, (other, trace)


def one_query_of(read, *arguments):
    """``read(*arguments)``'s rows, and the SQL of the one query it sent, as Django logged it with
    its values written in."""
    with CaptureQueriesContext(connection) as captured:
        rows = read(*arguments)
    assert len(captured.captured_queries) == 1, captured.captured_queries
    return rows, captured.captured_queries[0]["sql"]


def restricts_to_owner(sql, user) -> bool:
    """Whether ``sql`` reads the applications table and compares its ``owner_id`` with ``user``'s id,
    a value written in the query. psycopg writes a UUID as bare hex today; the hyphenated form is
    accepted too, so the check does not hang on how the value is spelled."""
    ids = "|".join(re.escape(form) for form in (user.pk.hex, str(user.pk)))
    return 'FROM "applications"' in sql and re.search(rf"\"owner_id\" = '(?:{ids})'", sql) is not None


@pytest.mark.parametrize("who", list(OWNER_NUMBERS))
def test_each_read_restricts_its_rows_to_the_callers_own_in_its_query(four_owners, who):
    """The security review's point: ``sync_reply`` leaves out a child whose application was not
    read, so a reply alone cannot show that each read filters by owner. Here each read is called
    directly, and two things are checked of it.

    - **Its rows** are the caller's alone, though all four owners' rows exist. The role passed to the
      link reads is the Administrator's, which reads every document and meeting here, so only the
      owner rule can hold the others back.
    - **Its one query** carries the owner rule: the SQL reads the applications table and compares
      its ``owner_id`` with the caller's id. If this fails, the read no longer restricts by owner in
      the database: either it returns everyone's rows, or it fetches them all and filters them in
      Python afterwards, which the row check alone would not notice and which would load every
      user's rows into memory on every sync."""
    mine = four_owners[who]
    # The premise: every owner's rows exist.
    assert (Contact.objects.count(), PhoneNumber.objects.count(), ApplicationDocument.objects.count(),
            ApplicationMeeting.objects.count()) == (4, 4, 4, 4)
    reads = [
        ("applications", application_sync.read_applications, (mine.user,), "pk", mine.application.pk),
        ("contacts", application_sync.read_contacts, (mine.user,), "id", mine.contact.pk),
        ("numbers", application_sync.read_phone_numbers, (mine.user,), "id", mine.number.pk),
        ("document links", application_sync.read_document_links, (mine.user, ADMINISTRATOR_ROLE_NAME), "pk",
         mine.document_link.pk),
        ("meeting links", application_sync.read_meeting_links, (mine.user, ADMINISTRATOR_ROLE_NAME), "pk",
         mine.meeting_link.pk),
    ]
    for what, read, arguments, key, expected in reads:
        rows, sql = one_query_of(read, *arguments)
        assert [getattr(row, key) for row in rows] == [expected], what
        assert restricts_to_owner(sql, mine.user), (what, sql)


def test_an_employee_who_owns_an_application_gets_their_own(employee):
    application = full_application(employee)
    body = synced(employee)
    assert [entry["application_id"] for entry in body] == [str(application.pk)]
    assert body[0]["documents"] and body[0]["meetings"] and body[0]["contacts"]


def test_an_account_with_no_applications_is_the_200_with_an_empty_list(session_client, employee, administrator):
    # Someone else's applications exist; the caller owns none.
    for owner in (employee, administrator):
        if owner.pk != session_client.user.pk:
            full_application(owner)
    _, token = make_token(session_client.user)
    response = sync(token)
    assert response.status_code == 200
    assert response.json() == []


# --- Linked titles, read as the detail reads them (C-14, C-15) ----------------------------------


def linked_four(owner):
    """An application linking a document and a meeting the Applicant role reads, and a document and a
    meeting only Administrators read, all set down without narrowing."""
    application = make_application(owner)
    readable_document = make_document(owner, title="Synthetic resume, readable", visible_to_roles=EMPLOYEE_SCOPE)
    hidden_document = make_document(owner, title="Synthetic ad, Administrators only",
                                    visible_to_roles=ADMINISTRATOR_ONLY)
    readable_meeting = make_meeting(title="Synthetic phone screen, readable", visible_to_roles=EMPLOYEE_SCOPE,
                                    meeting_date=datetime.date(2026, 11, 21))
    hidden_meeting = make_meeting(title="Synthetic panel, Administrators only", visible_to_roles=ADMINISTRATOR_ONLY,
                                  meeting_date=datetime.date(2026, 11, 22))
    link_document_without_narrowing(application, readable_document, APPLICATION_DOCUMENT_RESUME)
    link_document_without_narrowing(application, hidden_document, APPLICATION_DOCUMENT_JOB_AD)
    link_meeting_without_narrowing(application, readable_meeting)
    link_meeting_without_narrowing(application, hidden_meeting)
    return application, readable_document, hidden_document, readable_meeting, hidden_meeting


def test_a_link_the_role_reads_is_sent_with_exactly_three_fields_and_one_it_cannot_leaves_no_trace(employee):
    application, readable_document, hidden_document, readable_meeting, hidden_meeting = linked_four(employee)
    _, token = make_token(employee)

    response = sync(token)

    [entry] = response.json()
    assert set(entry) == APPLICATION_KEYS  # no count, no placeholder key
    assert entry["documents"] == [{"document_id": str(readable_document.pk),
                                   "title": "Synthetic resume, readable", "kind": APPLICATION_DOCUMENT_RESUME}]
    assert entry["meetings"] == [{"meeting_id": str(readable_meeting.pk),
                                  "title": "Synthetic phone screen, readable", "meeting_date": "2026-11-21"}]
    raw = response.content.decode()
    for trace in (str(hidden_document.pk), hidden_document.title, APPLICATION_DOCUMENT_JOB_AD,
                  str(hidden_meeting.pk), hidden_meeting.title):
        assert trace not in raw, trace
    # The links are still there: they are left out, not removed.
    assert ApplicationDocument.objects.filter(application=application).count() == 2
    assert ApplicationMeeting.objects.filter(application=application).count() == 2


def test_a_link_the_role_cannot_read_is_left_out_by_the_reads_own_query(employee):
    """The role's scope is a condition on each link read's query (invariant 1: filtered before
    anything else, never after), so a hidden link is never fetched. Each link read is called
    directly, and two things are checked of it:

    - **its rows** leave the hidden link out for the Applicant role, and, the mirror, return it for a
      role that reads it;
    - **its one query** carries the scope: the SQL tests ``visible_to_roles`` with the overlap
      operator against the Applicant role's effective roles, which hold no other role. If this fails,
      the scope is no longer applied in the database: a read that fetched every link and dropped
      the hidden ones in Python afterwards would pass the row check and fail this one, and so would
      a read scoped to the wrong role."""
    _, readable_document, hidden_document, readable_meeting, hidden_meeting = linked_four(employee)
    reads = [
        ("document links", application_sync.read_document_links, "document_id", readable_document, hidden_document),
        ("meeting links", application_sync.read_meeting_links, "meeting_id", readable_meeting, hidden_meeting),
    ]
    for what, read, key, readable, hidden in reads:
        links, sql = one_query_of(read, employee, APPLICANT_ROLE_NAME)
        assert [getattr(link, key) for link in links] == [readable.pk], what
        assert '"visible_to_roles" &&' in sql, (what, sql)
        assert f"'{APPLICANT_ROLE_NAME}'" in sql and f"'{ADMINISTRATOR_ROLE_NAME}'" not in sql, (what, sql)
        assert restricts_to_owner(sql, employee), (what, sql)

        mirror, _ = one_query_of(read, employee, ADMINISTRATOR_ROLE_NAME)
        assert {getattr(link, key) for link in mirror} == {readable.pk, hidden.pk}, what


def test_an_administrator_reads_both_its_own_and_employee_material(administrator):
    """Administrators read everything marked for Applicants (D-66), so all four links are sent: the
    job ad first, then the resume; the meetings by date."""
    _, readable_document, hidden_document, readable_meeting, hidden_meeting = linked_four(administrator)

    [entry] = synced(administrator)

    assert [d["document_id"] for d in entry["documents"]] == [str(hidden_document.pk), str(readable_document.pk)]
    assert [m["meeting_id"] for m in entry["meetings"]] == [str(readable_meeting.pk), str(hidden_meeting.pk)]


def test_a_role_changed_between_two_syncs_decides_the_second(employee, administrator_role, employee_role):
    """The token carries its owner's permissions and nothing more, read on each request (C-15)."""
    _, _, hidden_document, _, hidden_meeting = linked_four(employee)
    _, token = make_token(employee)

    def linked_ids():
        [entry] = sync(token).json()
        return {d["document_id"] for d in entry["documents"]} | {m["meeting_id"] for m in entry["meetings"]}

    assert {str(hidden_document.pk), str(hidden_meeting.pk)}.isdisjoint(linked_ids())
    User.objects.filter(pk=employee.pk).update(role=administrator_role)
    assert {str(hidden_document.pk), str(hidden_meeting.pk)} <= linked_ids()
    User.objects.filter(pk=employee.pk).update(role=employee_role)
    assert {str(hidden_document.pk), str(hidden_meeting.pk)}.isdisjoint(linked_ids())


# --- What is never sent ----------------------------------------------------------------------------


@pytest.fixture
def everything(session_client):
    """The caller's full application, its job ad with a stored original and extracted text, and its
    meeting with a transcript; and the caller's token."""
    user = session_client.user
    application = full_application(user)
    document = ApplicationDocument.objects.get(application=application).document
    document.file_path.save("synthetic-job-ad-original.txt", ContentFile(JOB_AD_TEXT.encode()), save=False)
    document.save(update_fields=["file_path"])
    meeting = ApplicationMeeting.objects.get(application=application).meeting
    device, token = make_token(user)
    return user, application, document, meeting, device, token


def assert_everything_is_in_the_reply(response, application, document, meeting):
    """The premise of the two tests below: the 200, the one application, and on it the very document
    and meeting that carry the forbidden values, so the scans look at a reply that holds them."""
    assert response.status_code == 200, response.content
    [entry] = response.json()
    assert entry["application_id"] == str(application.pk)
    assert [d["document_id"] for d in entry["documents"]] == [str(document.pk)]
    assert [m["meeting_id"] for m in entry["meetings"]] == [str(meeting.pk)]
    assert [len(contact["phone_numbers"]) for contact in entry["contacts"]] == [2]
    return entry


def test_every_level_carries_exactly_its_keys(everything):
    user, application, document, meeting, device, token = everything
    entry = assert_everything_is_in_the_reply(sync(token), application, document, meeting)

    assert set(entry) == APPLICATION_KEYS
    assert entry["prep_card"] is None  # until S6-2
    for contact in entry["contacts"]:
        assert set(contact) == CONTACT_KEYS
        for number in contact["phone_numbers"]:
            assert set(number) == NUMBER_KEYS
    assert all(set(linked) == DOCUMENT_KEYS for linked in entry["documents"])
    assert all(set(linked) == MEETING_KEYS for linked in entry["meetings"])


def test_no_forbidden_key_or_value_appears_at_any_depth(everything):
    user, application, document, meeting, device, token = everything
    response = sync(token)
    assert_everything_is_in_the_reply(response, application, document, meeting)
    body = response.json()

    keys = {key for _, key, _ in walk(body) if key is not None}
    assert keys & FORBIDDEN_KEYS == set()

    forbidden_values = {
        "the owner's email": user.email,
        "the owner's name": user.name,
        "the owner's id": str(user.pk),
        "the owner's password hash": user.password,
        "the job ad's extracted text": JOB_AD_TEXT,
        "a sentence of it": "Applicants should know SQL and Python",
        "the stored file's path": document.file_path.name,
        "the stored file's name": "synthetic-job-ad-original",
        "the meeting's transcript": meeting.transcript_text,
        "the token": token,
        "the token's hash": device.token_hash,
        "the password fingerprint": password_fingerprint(user.password),
    }
    raw = response.content.decode()
    strings = [item for _, _, item in walk(body) if isinstance(item, str)]
    for what, value in forbidden_values.items():
        assert value, what
        assert value not in raw, what
        assert not [string for string in strings if value in string], what


# --- Null, never "" (C-13) --------------------------------------------------------------------------


def test_every_blank_text_is_sent_as_null_at_every_depth(session_client):
    """Every optional text left blank, ``source`` above all; a document and a meeting with a blank
    title; and the required texts blanked by a write that goes around the model (``update()``),
    which the uniform rule sends as null too."""
    user = session_client.user
    application = make_application(user)  # every optional text blank, every date unset
    contact = make_contact(application, organisation="", role="", email="")
    number = make_phone_number(contact, MOBILE)  # no label
    link_document_without_narrowing(application, make_document(user, title=""), APPLICATION_DOCUMENT_OTHER)
    link_meeting_without_narrowing(application, make_meeting(title=""))
    Application.objects.filter(pk=application.pk).update(role_title="", employer="")
    Contact.objects.filter(pk=contact.pk).update(name="")
    PhoneNumber.objects.filter(pk=number.pk).update(e164="")

    [entry] = synced(user)

    assert [path for path, _, item in walk(entry) if item == ""] == []
    for name in ("role_title", "employer", "role_type", "source", "source_url", "next_step",
                 "resume_version_label", "notes", "applied_on", "closes_on", "next_step_due"):
        assert entry[name] is None, name
    [sent_contact] = entry["contacts"]
    assert {name: sent_contact[name] for name in ("name", "organisation", "role", "email")} == dict.fromkeys(
        ("name", "organisation", "role", "email")
    )
    assert sent_contact["phone_numbers"] == [{"phone_number_id": str(number.pk), "e164": None, "label": None}]
    assert entry["documents"][0]["title"] is None
    assert entry["meetings"][0]["title"] is None


def test_source_is_null_when_blank_and_its_value_otherwise(employee):
    blank = make_application(employee, role_title="No source")
    seek = make_application(employee, role_title="From Seek", source=APPLICATION_SOURCE_SEEK)
    sources = {entry["application_id"]: entry["source"] for entry in synced(employee)}
    assert sources == {str(blank.pk): None, str(seek.pk): APPLICATION_SOURCE_SEEK}


# --- Order --------------------------------------------------------------------------------------------


def test_applications_are_newest_first_and_a_tie_on_created_at_is_broken_by_id(session_client):
    user = session_client.user
    newest, tied_one, tied_two, oldest = (make_application(user, role_title=f"Application {n}") for n in range(4))
    now = newest.created_at
    instant = now - datetime.timedelta(days=1)
    Application.objects.filter(pk=oldest.pk).update(created_at=now - datetime.timedelta(days=2))
    Application.objects.filter(pk__in=[tied_one.pk, tied_two.pk]).update(created_at=instant)
    expected = [str(newest.pk), *sorted([str(tied_one.pk), str(tied_two.pk)]), str(oldest.pk)]

    body = synced(user)

    assert [entry["application_id"] for entry in body] == expected
    # The list route's order, ties included.
    assert [entry["application_id"] for entry in session_client.client.get("/api/applications").json()] == expected


@pytest.fixture
def ordered(session_client):
    """One application whose every list has ties to break: contacts sharing a name, and names
    whose order differs between Python and a typical database collation; numbers; documents of
    each kind and two "other" links at one instant; meetings sharing a date and a link time."""
    user = session_client.user
    application = make_application(user)
    for name in ("alex Lowercase", "Bea", "Bea", "Hiring Panel"):
        make_contact(application, name=name)
    numbered = make_contact(application, name="Avery Numbers")
    for typed in (MOBILE, LANDLINE, SWITCHBOARD, SECOND_MOBILE):
        make_phone_number(numbered, typed)
    for kind in (APPLICATION_DOCUMENT_OTHER, APPLICATION_DOCUMENT_COVER_LETTER, APPLICATION_DOCUMENT_OTHER,
                 APPLICATION_DOCUMENT_JOB_AD, APPLICATION_DOCUMENT_RESUME):
        link_document_without_narrowing(application, make_document(user, title=f"Synthetic {kind}"), kind)
    same_instant = ApplicationDocument.objects.filter(application=application).first().linked_at
    ApplicationDocument.objects.filter(application=application, kind=APPLICATION_DOCUMENT_OTHER).update(
        linked_at=same_instant
    )
    for day in (25, 22, 20, 22):
        link_meeting_without_narrowing(application, make_meeting(meeting_date=datetime.date(2026, 11, day)))
    ApplicationMeeting.objects.filter(application=application).update(
        linked_at=ApplicationMeeting.objects.filter(application=application).first().linked_at
    )
    return user, application


def test_every_list_is_in_the_documented_order_with_ties_broken_by_id(ordered):
    user, application = ordered
    [entry] = synced(user)

    contacts = list(Contact.objects.filter(application=application))
    expected_contacts = [str(c.pk) for c in sorted(contacts, key=lambda c: (c.name, str(c.pk)))]
    assert [c["contact_id"] for c in entry["contacts"]] == expected_contacts
    assert [c["name"] for c in entry["contacts"]] == ["Avery Numbers", "Bea", "Bea", "Hiring Panel", "alex Lowercase"]

    [numbered] = [c for c in entry["contacts"] if c["name"] == "Avery Numbers"]
    assert [n["e164"] for n in numbered["phone_numbers"]] == ["+61255503170", "+61370102481", "+61491570156",
                                                              "+61491570157"]

    kinds = [d["kind"] for d in entry["documents"]]
    assert kinds == [APPLICATION_DOCUMENT_JOB_AD, APPLICATION_DOCUMENT_RESUME, APPLICATION_DOCUMENT_COVER_LETTER,
                     APPLICATION_DOCUMENT_OTHER, APPLICATION_DOCUMENT_OTHER]
    others = [d["document_id"] for d in entry["documents"] if d["kind"] == APPLICATION_DOCUMENT_OTHER]
    assert others == sorted(others)  # same kind, same instant: by id

    assert [m["meeting_date"] for m in entry["meetings"]] == ["2026-11-20", "2026-11-22", "2026-11-22", "2026-11-25"]
    tied = [m["meeting_id"] for m in entry["meetings"] if m["meeting_date"] == "2026-11-22"]
    assert tied == sorted(tied)  # same date, same link time: by id


def test_a_link_of_a_blank_or_unknown_kind_is_tolerated_and_sorts_after_the_four_kinds(session_client):
    """Benjamin's ruling (C-12, "Addition, S2-5", "Ruled after the reviews"): such a link made the
    whole sync a 500. Now it is the 200; the link sorts after every known kind, then by link time,
    then by id; and its kind is sent as stored, null when blank."""
    user = session_client.user
    application = make_application(user)
    expected = link_documents_of_known_and_strange_kinds(application)

    [entry] = synced(user)

    assert [(d["document_id"], d["kind"]) for d in entry["documents"]] == [
        (str(link.document_id), link.kind or None) for link in expected
    ]
    assert [d["kind"] for d in entry["documents"]][-1] is None


def test_every_list_is_in_the_detail_routes_order(ordered, session_client):
    user, application = ordered
    [entry] = synced(user)
    detail = session_client.client.get(detail_url(application.pk)).json()

    assert [c["contact_id"] for c in entry["contacts"]] == [c["contact_id"] for c in detail["contacts"]]
    for sent, shown in zip(entry["contacts"], detail["contacts"], strict=True):
        assert [n["phone_number_id"] for n in sent["phone_numbers"]] == [
            n["phone_number_id"] for n in shown["phone_numbers"]
        ]
    assert [d["document_id"] for d in entry["documents"]] == [d["document_id"] for d in detail["documents"]]
    assert [m["meeting_id"] for m in entry["meetings"]] == [m["meeting_id"] for m in detail["meetings"]]


# --- One vocabulary with the detail route ------------------------------------------------------------


def none_if_blank(value):
    return None if value == "" else value


@pytest.mark.parametrize("filled", [True, False], ids=["every field filled", "every optional field blank"])
def test_every_value_both_routes_send_is_sent_under_the_same_name_in_the_same_form(session_client, filled):
    """The application, contact, number, document and meeting fields the detail route also sends:
    the same names, the same value, the same date and time format, ``""`` there being null here.
    And the only differences in keys are the ones the contract names."""
    user = session_client.user
    if filled:
        application = full_application(user)
    else:
        application = make_application(user)
        make_phone_number(make_contact(application, organisation="", role="", email=""), MOBILE)
        link_document_without_narrowing(application, make_document(user), APPLICATION_DOCUMENT_OTHER)
        link_meeting_without_narrowing(application, make_meeting())
    [entry] = synced(user)
    detail = session_client.client.get(detail_url(application.pk)).json()

    assert set(entry) - set(detail) == {"prep_card"}
    assert set(detail) - set(entry) == {"status_events"}
    for name in APPLICATION_FIELDS:
        assert entry[name] == none_if_blank(detail[name]), name

    for sent, shown in zip(entry["contacts"], detail["contacts"], strict=True):
        assert set(shown) == set(sent)
        for name in CONTACT_KEYS - {"phone_numbers"}:
            assert sent[name] == none_if_blank(shown[name]), name
        for sent_number, shown_number in zip(sent["phone_numbers"], shown["phone_numbers"], strict=True):
            assert set(shown_number) - set(sent_number) == {"valid"}
            for name in NUMBER_KEYS:
                assert sent_number[name] == none_if_blank(shown_number[name]), name

    for sent, shown in zip(entry["documents"], detail["documents"], strict=True):
        assert set(shown) - set(sent) == {"file_type", "status", "linked_at"}
        assert sent == {name: none_if_blank(shown[name]) for name in DOCUMENT_KEYS}
    for sent, shown in zip(entry["meetings"], detail["meetings"], strict=True):
        assert set(shown) - set(sent) == {"linked_at"}
        assert sent == {name: none_if_blank(shown[name]) for name in MEETING_KEYS}


def test_ids_are_sent_in_the_hyphenated_form_with_no_colon(employee):
    """C-12: a demo id on the phone starts with ``demo:``, and relies on a server id never holding a
    colon."""
    full_application(employee)
    ids = [item for _, key, item in walk(synced(employee)) if key and key.endswith("_id")]
    assert ids and all(str(uuid.UUID(value)) == value and ":" not in value for value in ids)


# --- A fixed number of queries ---------------------------------------------------------------------------


def queries_of_one_sync(user):
    _, token = make_token(user)
    with CaptureQueriesContext(connection) as queries:
        response = sync(token)
    assert response.status_code == 200
    return response.json(), [query["sql"] for query in queries.captured_queries]


def test_the_number_of_queries_does_not_grow_with_the_data(session_client):
    user = session_client.user
    application = make_application(user)
    make_phone_number(make_contact(application), MOBILE)
    small, small_queries = queries_of_one_sync(user)

    for index in range(5):
        more = make_application(user, role_title=f"Application {index}")
        for contact_index in range(4):
            contact = make_contact(more, name=f"Contact {contact_index}")
            for typed in (MOBILE, LANDLINE, SWITCHBOARD):
                make_phone_number(contact, typed)
        for kind in (APPLICATION_DOCUMENT_JOB_AD, APPLICATION_DOCUMENT_OTHER):
            link_document_without_narrowing(more, make_document(user), kind)
        for _ in range(2):
            link_meeting_without_narrowing(more, make_meeting())
    large, large_queries = queries_of_one_sync(user)

    assert len(small) == 1 and len(large) == 6
    assert sum(len(contact["phone_numbers"]) for entry in large for contact in entry["contacts"]) == 61
    assert len(large_queries) == len(small_queries), (small_queries, large_queries)
    # Under the test runner: the token's lookup, the savepoint the sync's block opens inside the test's
    # transaction, the role, the five reads (applications, contacts, numbers, document links, meeting
    # links), and the savepoint's release. Nine in all. Where the block is the outermost transaction,
    # as in production, the savepoint is replaced by a BEGIN and the SET TRANSACTION, and its release
    # by the COMMIT: ten, as Django logs them, which test_cr06_sync_snapshot.py counts. In either, a
    # token whose last use is an hour or more old adds its one UPDATE of last_used_at.
    assert len(large_queries) == 9, large_queries
    # The role is read once, from the users row (caller_role); the token's lookup joins it otherwise.
    assert sum('FROM "users"' in sql for sql in large_queries) == 1, large_queries


# --- The rate, the methods, the headers ------------------------------------------------------------------


def assert_rate_throttled(response):
    assert response.status_code == 429, response.content
    assert set(response.json()) == {"detail"}
    assert response.json()["detail"].startswith("Request was throttled. Expected available in ")
    assert int(response["Retry-After"]) > 0


def test_the_sync_scope_answers_429_past_its_rate_and_a_refused_token_is_still_the_401(session_client):
    make_application(session_client.user)
    _, token = make_token(session_client.user)
    for number in range(1, SYNC_LIMIT + 1):
        assert sync(token).status_code == 200, number

    throttled = sync(token)
    assert_rate_throttled(throttled)
    assert_never_cached(throttled, "the sync's 429")
    # The order of refusals, the 401 before the 429. These two hold by construction and cannot fail on
    # their own: a refused token, or no credentials, has no user, so it can never be counted in this
    # user's budget, whatever order the checks run in. The test below, of requests without
    # credentials, is the one that fails if the rate were ever checked before the permission.
    assert_refused(APIClient().get(SYNC_URL, HTTP_AUTHORIZATION=f"Bearer {'A' * 43}"))
    assert_refused(APIClient().get(SYNC_URL), NOT_PROVIDED)


def test_a_request_without_credentials_never_reaches_the_rate(employee):
    """DRF checks the permission before the rate, so a request with no credentials is the 401 and is
    never counted. Were the rate checked first, it would count such requests per client address, in
    this same scope, and the eleventh here would be the 429."""
    for number in range(1, SYNC_LIMIT + 3):
        assert_refused(APIClient().get(SYNC_URL), NOT_PROVIDED)


def test_a_refused_token_spends_nothing_of_the_budget(session_client):
    """Holds by construction, like the two checks above: a refused token is refused while the
    request is authenticated, before any user exists to count it against. Kept as a statement of
    the contract's "a request refused with the 401 spends nothing"."""
    for _ in range(SYNC_LIMIT + 2):
        assert APIClient().get(SYNC_URL, HTTP_AUTHORIZATION=f"Bearer {'A' * 43}").status_code == 401
    _, token = make_token(session_client.user)
    for number in range(1, SYNC_LIMIT + 1):
        assert sync(token).status_code == 200, number


def test_a_refused_method_spends_the_budget_and_past_it_the_429_comes_before_the_405(session_client):
    """The rate is checked before the method is looked at (C-12, "Addition, S2-5", "Known and
    accepted"): POSTs refused with the 405 spend the budget a GET then finds empty, and past the rate
    a POST is the 429, not the 405."""
    _, token = make_token(session_client.user)
    client = token_client(token)
    for number in range(1, SYNC_LIMIT + 1):
        assert client.post(SYNC_URL).status_code == 405, number
    assert_rate_throttled(client.get(SYNC_URL))
    assert_rate_throttled(client.post(SYNC_URL))


def test_the_budget_is_the_users_not_the_tokens_and_not_another_users(employee, administrator):
    """Two phones of one account share one budget; another account's is its own, from either role."""
    _, first_phone = make_token(employee)
    _, second_phone = make_token(employee, "Second test phone")
    for number in range(SYNC_LIMIT):
        assert sync(first_phone).status_code == 200, number
    assert_rate_throttled(sync(second_phone))

    _, administrators = make_token(administrator)
    assert sync(administrators).status_code == 200


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete", "head", "options"])
def test_only_get_is_allowed(session_client, method):
    _, token = make_token(session_client.user)
    response = getattr(token_client(token), method)(SYNC_URL)
    assert response.status_code == 405
    assert response["Allow"] == "GET"
    assert_never_cached(response, f"the sync's 405 for {method}")
    # Without a token, every method is the 401 first. Django's test client drops a HEAD reply's body,
    # as a server does, so for HEAD only the status and the scheme are left to compare.
    anonymous = getattr(APIClient(), method)(SYNC_URL)
    if method == "head":
        assert (anonymous.status_code, anonymous["WWW-Authenticate"]) == (401, "Bearer")
    else:
        assert_refused(anonymous, NOT_PROVIDED)


def test_the_200_and_the_401_are_never_cached(session_client):
    full_application(session_client.user)
    _, token = make_token(session_client.user)
    assert_never_cached(sync(token), "the sync's 200")
    assert_never_cached(APIClient().get(SYNC_URL), "the sync's 401")


def test_a_token_request_gets_no_cookie(session_client):
    _, token = make_token(session_client.user)
    response = sync(token)
    assert response.status_code == 200
    assert not response.cookies


# --- The snapshot: what can be shown inside the test runner's transaction -----------------------------


def test_no_database_wraps_a_request_in_a_transaction():
    """The snapshot rests on this: with ATOMIC_REQUESTS off, the sync's block is the outermost
    transaction of the request, so its first statement can set the isolation."""
    from django.db import connections

    assert all(not connections[alias].settings_dict["ATOMIC_REQUESTS"] for alias in connections)
    assert not settings.DATABASES["default"].get("ATOMIC_REQUESTS", False)


def test_inside_the_test_runners_transaction_the_isolation_is_not_set_and_the_reply_still_comes(session_client):
    """pytest-django's ordinary test runs inside a block of Django's TestCase, which has already
    run queries, so the sync cannot set its isolation there and does not try. With
    ``transaction=True``, as in production, it does (test_cr06_sync_snapshot.py)."""
    full_application(session_client.user)
    body, queries = queries_of_one_sync(session_client.user)
    assert len(body) == 1
    assert not [sql for sql in queries if "SET TRANSACTION" in sql.upper()]


def test_one_snapshot_says_whether_it_set_the_isolation():
    with application_sync.one_snapshot() as isolated:
        assert isolated is False  # inside the test runner's block


def test_with_atomic_requests_turned_on_the_sync_fails_loudly(session_client, monkeypatch):
    """C-12, "Addition, S2-5", "Decided in the build": if ATOMIC_REQUESTS were ever turned on, the
    route fails with a 500 rather than quietly losing its snapshot. With the setting on, Django wraps
    the view in a transaction of its own (``BaseHandler.make_view_atomic``), the sync's durable block
    refuses to nest in it, and the test client raises what the server would answer as a 500."""
    make_application(session_client.user)
    _, token = make_token(session_client.user)
    monkeypatch.setitem(connection.settings_dict, "ATOMIC_REQUESTS", True)
    with pytest.raises(RuntimeError, match="durable atomic block"):
        sync(token)


def test_inside_any_other_transaction_the_sync_refuses_rather_than_reading_without_its_snapshot(session_client):
    """``durable=True``: nested in a block that is not the test runner's own, as ATOMIC_REQUESTS or
    a caller's transaction would nest it, the route raises instead of reading under READ COMMITTED."""
    make_application(session_client.user)
    _, token = make_token(session_client.user)
    with transaction.atomic():
        with pytest.raises(RuntimeError, match="durable atomic block"):
            sync(token)


# --- Fiction numbers only ---------------------------------------------------------------------------------


def test_every_number_here_is_a_fiction_number():
    """Every number this file types normalises to one on the phone's allow-list, read from
    ``AcmaFictionNumbers.kt`` (the root CLAUDE.md allows no real personal data anywhere)."""
    outside = {normalise_phone_number(typed) for typed in NUMBERS_TYPED} - phones_allow_list()
    assert sorted(outside) == []
