"""CR-13 (S2-6): the server's demo loader, ``apps/applications/demo_data.py`` and its command.

What these tests prove:

- **A full load, for an owner of either role**: the counts and statuses are the demo set's; each
  status history is the documented path, by the owner; every application at or past Applied that
  has a job ad passes ``has_job_ad_text()``; the job ads and the resume are ingested once each,
  indexed, with extracted text and chunks, and linked by the expected kinds; each call log is an
  indexed meeting holding the composed note, on the call's date; dates are counted from the
  server's local date; everything is visible to the owner's role only.
- **Every document and meeting is created narrow**: ingestion is given the owner's role alone, so
  each link's narrowing finds nothing to write; and the loader creates no link except through
  ``links.py`` (a source scan).
- **Refusals, each leaving the database and ``MEDIA_ROOT`` as they were**: an owner who is missing,
  not an address or retired; an account already used (an application, a device token or an
  uploaded document, each from both roles), including one used between the first check and the
  lock; a role that cannot contribute content; an AI provider whose health check fails; and a file
  with an unknown status, source or call type, a number that does not normalise, a path outside its
  folder or one resolving outside the data folder, a missing file, a file over the upload ceiling,
  an unknown format version or key, Applied without an ad, a note too short to index, or bytes
  already stored.
- **All or nothing**: a failure injected midway leaves no row and no stored file, and a stored file
  that cannot be removed does not stop the rest being removed. The owner's row is locked FOR NO KEY
  UPDATE, on the users row alone: the SQL is pinned (``FOR NO KEY UPDATE OF "users"``); no second
  transaction is run against it.
- **The command** needs ``--owner``, takes no folder option, and turns a refusal into a
  ``CommandError``.
- **The indexing rule and ``--allow-unindexed``**, for a document and for a meeting alone; a job ad
  refused at Applied, and each of the linking module's two refusals, reached through a change to
  the roles table during the load, are clean refusals whose messages fit them; a failed
  classification fails nothing.
- **The real files**: every composed call note clears ``DEMO_NOTE_MINIMUM_WORDS`` and each call
  log's own words the platform's minimum; every ad clears the minimum; no note reaches the summary
  minimum; every phone number in ``demo-data/`` is on the phone's fiction allow-list; the call types
  and the format's values are the phone's. These read ``demo-data/`` and the phone's sources and
  touch no database.

The API surfaces (sync, and C-15 from both roles) are ``apps/api/tests/test_cr13_demo_data.py``'s.
The keyword-only linking parameter is ``test_links.py``'s. Every value here is synthetic.
"""

import ast
import io
import json
import os
import re
import shutil
from datetime import time, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.accounts.models import RolePermission
from apps.ai.base import ProviderUnavailable
from apps.applications import demo_data, links
from apps.applications.demo_data import (
    AD_FOLDER,
    APPLICATION_KEYS,
    CALL_LOG_KEYS,
    CALL_TYPE_LABELS,
    CONTACT_KEYS,
    FORMAT_VERSION,
    KEY_PATTERN,
    MANIFEST,
    MAXIMUM_DAY_OFFSET,
    PATH_PATTERN,
    PHONE_NUMBER_KEYS,
    RELATIVE_DATE_KEYS,
    RELATIVE_MOMENT_KEYS,
    RESUME_FOLDER,
    SNAPSHOT_KEYS,
    TIME_PATTERN,
    TOP_LEVEL_KEYS,
    DemoLoadError,
    call_title,
    compose_call_note,
    default_data_directory,
    job_ad_title,
    load_demo_data,
    read_demo_set,
    resume_title,
    status_path,
)
from apps.applications.device_tokens import issue_device_token
from apps.applications.models import (
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
    DeviceToken,
    PhoneNumber,
    StatusEvent,
)
from apps.applications.phone_numbers import normalise_phone_number, to_e164
from apps.applications.tests.builders import make_application, make_document
from apps.applications.tests.test_phone_agreement import SOURCES, read, stored_values
from apps.applications.tests.test_phone_number_cases import phones_allow_list
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_DRAFT,
    APPLICATION_STATUS_VALUES,
    CONTRIBUTE_CONTENT_PERMISSION,
    DOCUMENT_INDEXED,
    DOCUMENT_INDEXING_FAILED,
    MEETING_INDEXED,
    MEETING_PROCESSING_FAILED,
    MINIMUM_CONTENT_LENGTH,
    MINIMUM_SUMMARY_TRANSCRIPT_LENGTH,
    SOURCE_TYPES,
)
from apps.documents.models import (
    ContentChunk,
    ContentTag,
    Department,
    Document,
    DocumentAnalysis,
    ExtractedContent,
    Tag,
)
from apps.ingestion.chunking import length_in_tokens
from apps.ingestion.signatures import compute_content_hash
from apps.meetings.models import ActionItem, Meeting, MeetingAttendee, MeetingSummary
from apps.retrieval.scoping import permission_scope

DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
DEMO_DATA = default_data_directory()
SET = json.loads((DEMO_DATA / MANIFEST).read_text(encoding="utf-8"))
APPLICATIONS = SET["applications"]
CALL_TYPE_ENUM = SOURCES / "data" / "local" / "entity" / "CallType.kt"
DEMO_READER = SOURCES / "data" / "demo" / "DemoDataReader.kt"
DEMO_FORMAT = SOURCES / "data" / "demo" / "DemoDataFormat.kt"

# The demo set's own margin over the platform's MINIMUM_CONTENT_LENGTH for a composed call note: a
# decision made within the S2-6 plan (recorded in docs/decisions/2026-11-29-demo-data-format.md,
# "Addition, S2-6"), not a platform rule. The platform refuses a transcript under 50 words; the demo
# set's composed notes stay at 60 or more, so that an edit to a call log cannot quietly fall under.
DEMO_NOTE_MARGIN = 10
DEMO_NOTE_MINIMUM_WORDS = MINIMUM_CONTENT_LENGTH + DEMO_NOTE_MARGIN


# --- What the real set holds, read from the file ------------------------------------------------


def snapshot_of(entry):
    return entry.get("snapshot") or {}


def ad_paths():
    return sorted({snapshot_of(entry)["adFile"] for entry in APPLICATIONS if snapshot_of(entry)})


def resume_paths():
    return sorted({snapshot_of(entry)["resumeFile"] for entry in APPLICATIONS
                   if snapshot_of(entry).get("resumeFile")})


def contacts_of(entry):
    return entry.get("contacts", [])


def numbers_of(entry):
    return [number["number"] for contact in contacts_of(entry) for number in contact.get("phoneNumbers", [])]


def call_logs():
    return [(entry, call) for entry in APPLICATIONS for call in entry.get("callLogs", [])]


def plan(visible_to_roles=(APPLICANT_ROLE_NAME,), directory=DEMO_DATA):
    return read_demo_set(directory, today=timezone.localdate(), visible_to_roles=list(visible_to_roles))


# --- Database and disk state ----------------------------------------------------------------------


def rows():
    """Every table a load writes, or that ingestion and classification could write on its behalf
    (tags, departments, summaries, action items), and the device tokens a refusal test makes,
    counted."""
    return {
        "applications": Application.objects.count(),
        "contacts": Contact.objects.count(),
        "phone numbers": PhoneNumber.objects.count(),
        "status events": StatusEvent.objects.count(),
        "document links": ApplicationDocument.objects.count(),
        "meeting links": ApplicationMeeting.objects.count(),
        "device tokens": DeviceToken.objects.count(),
        "documents": Document.objects.count(),
        "extracted content": ExtractedContent.objects.count(),
        "analyses": DocumentAnalysis.objects.count(),
        "tags": Tag.objects.count(),
        "content tags": ContentTag.objects.count(),
        "departments": Department.objects.count(),
        "meetings": Meeting.objects.count(),
        "attendees": MeetingAttendee.objects.count(),
        "meeting summaries": MeetingSummary.objects.count(),
        "action items": ActionItem.objects.count(),
        "chunks": ContentChunk.objects.count(),
    }


def stored_files(media_root):
    return sorted(str(path.relative_to(media_root)) for path in media_root.rglob("*") if path.is_file())


@pytest.fixture(params=["employee", "administrator"])
def owner(request):
    """An owner of each role: both shipped roles may own applications (C-13)."""
    return request.getfixturevalue(request.param)


def copy_of_demo_data(tmp_path, change=None):
    """The real folder, copied, with ``change(manifest)`` applied to the parsed manifest."""
    target = tmp_path / "demo-data-copy"
    shutil.copytree(DEMO_DATA, target)
    if change is not None:
        manifest = json.loads((target / MANIFEST).read_text(encoding="utf-8"))
        change(manifest)
        (target / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target


def application(manifest, key):
    return next(entry for entry in manifest["applications"] if entry["key"] == key)


# --- A full load, from both roles --------------------------------------------------------------------


@pytest.mark.django_db
def test_a_full_load_writes_the_demo_set(owner, media_root):
    today = timezone.localdate()
    report = load_demo_data(owner_email=owner.email)
    role = [permission_scope(owner)]

    # The counts are the set's.
    assert report.applications == len(APPLICATIONS) == Application.objects.filter(owner=owner).count()
    assert report.contacts == sum(len(contacts_of(entry)) for entry in APPLICATIONS) == Contact.objects.count()
    assert report.phone_numbers == sum(len(numbers_of(entry)) for entry in APPLICATIONS) == PhoneNumber.objects.count()
    assert len(report.documents) == len(ad_paths()) + len(resume_paths()) == Document.objects.count()
    assert len(report.meetings) == len(call_logs()) == Meeting.objects.count()
    assert report.document_links[APPLICATION_DOCUMENT_JOB_AD] == len(ad_paths())
    assert report.document_links[APPLICATION_DOCUMENT_RESUME] == sum(
        1 for entry in APPLICATIONS if snapshot_of(entry).get("resumeFile"))
    assert report.meeting_links == len(call_logs()) == ApplicationMeeting.objects.count()
    assert report.status_events == StatusEvent.objects.count()

    for entry in APPLICATIONS:
        row = Application.objects.get(owner=owner, role_title=entry["roleTitle"], employer=entry["employer"])
        has_ad = bool(snapshot_of(entry))
        # The status is the set's, reached along the documented path, by the owner.
        assert row.status == entry["status"], entry["key"]
        events = list(row.status_events.all())
        assert [event.to_status for event in events] == [APPLICATION_DRAFT, *status_path(entry["status"], has_job_ad=has_ad)]
        assert {event.changed_by_id for event in events} == {owner.pk}
        assert len(events) <= 3
        # CR-02: at or past Applied with an ad means the ad's text is there, read as the owner reads it.
        if has_ad and entry["status"] != APPLICATION_DRAFT:
            assert row.has_job_ad_text(), entry["key"]
        # Dates are counted from the server's local date.
        for field_name, key in (("applied_on", "appliedOn"), ("closes_on", "closesOn"), ("next_step_due", "nextStepDue")):
            expected = today + timedelta(days=entry[key]["day"]) if key in entry else None
            assert getattr(row, field_name) == expected, (entry["key"], key)
        assert row.source == entry.get("source", "")
        assert row.notes == entry.get("notes", "")
        # Contacts and numbers, each number normalised by the model.
        assert sorted(row.contacts.values_list("name", flat=True)) == sorted(c["name"] for c in contacts_of(entry))
        assert sorted(PhoneNumber.objects.filter(contact__application=row).values_list("e164", flat=True)) == sorted(
            normalise_phone_number(number) for number in numbers_of(entry))
        # Links of the expected kinds, to the expected documents.
        linked = {link.kind: link.document for link in ApplicationDocument.objects.filter(application=row)
                  .select_related("document")}
        expected_kinds = set()
        if has_ad:
            expected_kinds.add(APPLICATION_DOCUMENT_JOB_AD)
            assert linked[APPLICATION_DOCUMENT_JOB_AD].title == job_ad_title(entry["roleTitle"], entry["employer"])
            if snapshot_of(entry).get("resumeFile"):
                expected_kinds.add(APPLICATION_DOCUMENT_RESUME)
                assert linked[APPLICATION_DOCUMENT_RESUME].title == resume_title(snapshot_of(entry)["resumeFile"])
        assert set(linked) == expected_kinds, entry["key"]
        # One meeting per call log, on the call's date, holding the composed note.
        meetings = Meeting.objects.filter(pk__in=ApplicationMeeting.objects.filter(application=row)
                                          .values("meeting_id"))
        calls = entry.get("callLogs", [])
        assert meetings.count() == len(calls)
        for call in calls:
            meeting = meetings.get(title=call_title(call["callType"], entry["roleTitle"], entry["employer"]),
                                   meeting_date=today + timedelta(days=call["startedAt"]["day"]))
            assert meeting.transcript_text == compose_call_note(
                role_title=entry["roleTitle"], employer=entry["employer"], call_type=call["callType"],
                who_called=call.get("whoCalled", ""), questions=call.get("questionsAsked", []),
                outcome=call.get("outcome", ""), next_step=call.get("nextStep", ""),
                next_step_due=today + timedelta(days=call["nextStepDue"]["day"]) if "nextStepDue" in call else None,
            )

    # Each file ingested once, indexed, with text and chunks, owned by the owner, its role only.
    for document in Document.objects.all():
        assert document.status == DOCUMENT_INDEXED
        assert document.uploaded_by_id == owner.pk
        assert document.visible_to_roles == role
        assert ExtractedContent.objects.get(document=document).extracted_text.strip()
        chunks = ContentChunk.objects.filter(source_type=DOCUMENT_SOURCE_TYPE, source_id=document.pk)
        assert chunks.exists() and all(chunk.visible_to_roles == role for chunk in chunks)
    resume = Document.objects.get(title=resume_title(resume_paths()[0]))
    assert ApplicationDocument.objects.filter(document=resume).count() == report.document_links[APPLICATION_DOCUMENT_RESUME]
    for meeting in Meeting.objects.all():
        assert meeting.status == MEETING_INDEXED
        assert meeting.visible_to_roles == role
        chunks = ContentChunk.objects.filter(source_type=MEETING_SOURCE_TYPE, source_id=meeting.pk)
        assert chunks.exists() and all(chunk.visible_to_roles == role for chunk in chunks)
    assert not MeetingAttendee.objects.exists()
    # The originals are stored, one per document.
    assert len(stored_files(media_root)) == Document.objects.count()
    assert [item.status for item in report.documents] == [DOCUMENT_INDEXED] * len(report.documents)
    assert [item.status for item in report.meetings] == [MEETING_INDEXED] * len(report.meetings)
    assert report.unindexed == []


@pytest.mark.django_db
def test_the_command_reports_what_it_loaded_and_what_it_did_not(administrator):
    out = io.StringIO()
    call_command("load_demo_data", "--owner", administrator.email, stdout=out)
    printed = out.getvalue()
    prep_cards = sum(1 for entry in APPLICATIONS if entry.get("prepCard"))
    match_scores = sum(1 for entry in APPLICATIONS if entry.get("matchScore"))
    assert f"Loaded the demo set into {administrator.email}: {len(APPLICATIONS)} applications" in printed
    assert (f"Not loaded, on purpose: {prep_cards} prep cards and {match_scores} match scores. The server has "
            f"no model for prep cards until S6-2, or for match scores until the Pro phase (CR-10).") in printed
    for path in [*ad_paths(), *resume_paths()]:
        assert f"{DOCUMENT_INDEXED}: " in printed and f"({path})" in printed
    assert "not indexed" not in printed


@pytest.mark.django_db
def test_every_document_and_meeting_is_created_narrow_so_linking_writes_nothing(owner, monkeypatch):
    """C-15: created visible to the owner's role, never created wide and narrowed by the link. A
    regression to "create wide, narrow on link" would pass the full load's end state and fail here:
    ingestion would be given another list, or a link's narrowing would report a write."""
    given, narrowings = [], []
    real_document, real_meeting, real_narrow = (
        demo_data.ingest_and_index_document, demo_data.ingest_meeting_transcript, links.narrow_to_owner)

    def document_spy(**kwargs):
        given.append(("document", list(kwargs["visible_to_roles"])))
        return real_document(**kwargs)

    def meeting_spy(**kwargs):
        given.append(("meeting", list(kwargs["visible_to_roles"])))
        return real_meeting(**kwargs)

    def narrow_spy(*args, **kwargs):
        narrowings.append(real_narrow(*args, **kwargs))
        return narrowings[-1]

    monkeypatch.setattr(demo_data, "ingest_and_index_document", document_spy)
    monkeypatch.setattr(demo_data, "ingest_meeting_transcript", meeting_spy)
    monkeypatch.setattr(links, "narrow_to_owner", narrow_spy)

    report = load_demo_data(owner_email=owner.email)

    role = [permission_scope(owner)]
    assert sorted(kind for kind, _ in given) == sorted(
        ["document"] * len(report.documents) + ["meeting"] * len(report.meetings))
    assert {tuple(roles) for _, roles in given} == {tuple(role)}
    links_made = sum(report.document_links.values()) + report.meeting_links
    assert narrowings == [False] * links_made  # every narrowing found the row narrow already


def test_the_loader_creates_links_only_through_the_linking_module():
    """C-15's row for S2-6: never a link set down through the models, which would not narrow, and
    never a bulk write or loaddata (C-13). A scan of the module's names and attributes."""
    tree = ast.parse((Path(demo_data.__file__)).read_text(encoding="utf-8"))
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    forbidden = {"ApplicationDocument", "ApplicationMeeting", "bulk_create", "bulk_update", "loaddata",
                 "save_base", "_base_manager"}
    assert (names | attributes) & forbidden == set()
    assert {"link_document", "link_meeting"} <= attributes


# --- The status path ------------------------------------------------------------------------------


@pytest.mark.parametrize("target", APPLICATION_STATUS_VALUES)
def test_the_status_path_goes_through_applied_only_with_an_ad(target):
    with_ad = status_path(target, has_job_ad=True)
    without_ad = status_path(target, has_job_ad=False)
    if target == APPLICATION_DRAFT:
        assert with_ad == without_ad == []
    elif target == APPLICATION_APPLIED:
        assert with_ad == without_ad == [APPLICATION_APPLIED]
    else:
        assert with_ad == [APPLICATION_APPLIED, target]
        assert without_ad == [target]


# --- Refusals, each leaving nothing behind --------------------------------------------------------------


def refused(media_root, *, contains, **load):
    before = rows()
    with pytest.raises(DemoLoadError) as caught:
        load_demo_data(**load)
    assert contains in str(caught.value), str(caught.value)
    assert rows() == before
    assert stored_files(media_root) == []
    return str(caught.value)


@pytest.mark.django_db
def test_an_address_that_names_no_account_is_refused(media_root):
    message = refused(media_root, owner_email="nobody.placeholder@example.com", contains="No account has the address")
    assert "never creates an account" in message


@pytest.mark.django_db
@pytest.mark.parametrize("address", ["", "   ", "not an address", "nobody\x00@example.com", None])
def test_an_owner_that_is_not_an_address_is_refused_before_any_lookup(media_root, address):
    refused(media_root, owner_email=address, contains="is not an email address")


@pytest.mark.django_db
def test_a_retired_owner_is_refused(owner, media_root):
    owner.set_unusable_password()
    owner.save(update_fields=["password"])
    refused(media_root, owner_email=owner.email, contains="is retired")


@pytest.mark.django_db
def test_the_address_is_matched_as_the_platform_stores_it(employee, media_root):
    """Addresses are stored in lower case (D-02), so the owner is found however the address is typed."""
    report = load_demo_data(owner_email=f"  {employee.email.upper()} ")
    assert report.applications == len(APPLICATIONS)


def use_account(owner, signal):
    """Leave one sign that ``owner`` has been used. An account in real use may have no application
    yet but a phone signed in or documents uploaded, and loading nine fake applications into it
    would put them on the real phone, with no marker to remove them by."""
    if signal == "an application":
        make_application(owner)
    elif signal == "a device token":
        issue_device_token(owner, "Test phone", now=timezone.now())
    else:  # a document the owner uploaded, visible to Applicants, so to either owner's role (D-66)
        make_document(owner, title="Synthetic real upload")


USE_SIGNALS = {
    "an application": "it already has applications",
    "a device token": "a phone has been signed in to it",
    "an uploaded document": "it has uploaded documents",
}


@pytest.mark.django_db
@pytest.mark.parametrize("signal", list(USE_SIGNALS))
def test_an_account_that_has_been_used_is_refused(owner, media_root, signal):
    use_account(owner, signal)
    message = refused(media_root, owner_email=owner.email, contains=f"has been used: {USE_SIGNALS[signal]}")
    assert "The demo set loads only into an account that has never been used." in message


@pytest.mark.django_db
def test_a_document_someone_else_uploaded_does_not_count_as_use(employee, administrator):
    make_document(administrator, title="Synthetic upload by another account")
    assert load_demo_data(owner_email=employee.email).applications == len(APPLICATIONS)


@pytest.mark.django_db
@pytest.mark.parametrize("signal", list(USE_SIGNALS))
def test_a_use_between_the_first_check_and_the_lock_is_refused_under_the_lock(
    administrator, media_root, monkeypatch, signal
):
    """The account is checked again once its row is locked: here it is used just after the first
    check, while the files are read, as a create from the web app at that moment would use it."""
    real_read = demo_data.read_demo_set

    def read_then_use(*args, **kwargs):
        plan = real_read(*args, **kwargs)
        use_account(administrator, signal)
        return plan

    monkeypatch.setattr(demo_data, "read_demo_set", read_then_use)
    before = rows()
    with pytest.raises(DemoLoadError, match=f"has been used: {USE_SIGNALS[signal]}"):
        load_demo_data(owner_email=administrator.email)
    after = rows()
    used = {"an application": ["applications", "status events"], "a device token": ["device tokens"],
            "an uploaded document": ["documents", "extracted content"]}[signal]
    assert {table: after[table] - before[table] for table in after if after[table] != before[table]} == {
        table: 1 for table in used}
    assert stored_files(media_root) == []


@pytest.mark.django_db
def test_an_owner_whose_role_cannot_contribute_content_is_refused(employee, employee_role, media_root):
    RolePermission.objects.filter(role=employee_role, permission__permission_name=CONTRIBUTE_CONTENT_PERMISSION).delete()
    refused(media_root, owner_email=employee.email, contains=f"does not hold {CONTRIBUTE_CONTENT_PERMISSION}")


@pytest.mark.django_db
def test_a_folder_without_a_manifest_is_refused(employee, media_root, tmp_path):
    refused(media_root, owner_email=employee.email, data_dir=tmp_path, contains=f"there is no {MANIFEST}")


def _set(key, *path):
    """A change that sets, in the application ``key``, the value at ``path`` (keys and list indexes,
    the last item being the value)."""
    *steps, last, value = path

    def change(manifest):
        node = application(manifest, key)
        for step in steps:
            node = node[step]
        node[last] = value
    return change


def _drop(key, field_name):
    def change(manifest):
        del application(manifest, key)[field_name]
    return change


def _append_call(key, call):
    def change(manifest):
        application(manifest, key)["callLogs"].append(call)
    return change


def _drop_call_number(key, index):
    def change(manifest):
        del application(manifest, key)["callLogs"][index]["number"]
    return change


SHORT_CALL = {"number": None, "startedAt": {"day": -31, "time": "10:00"}, "callType": "other",
              "outcome": "Brief call"}

# (change to the manifest, part of the message), each refused before anything is written. The
# Android suite's DemoDataMalformedTest breaks the same file in most of the same ways.
FILE_REFUSALS = {
    "unknown status": (_set("health-intern", "status", "Shortlisted"), "status 'Shortlisted' is not one of"),
    "unknown source": (_set("freight-data-intern", "source", "Jobs board"), "source 'Jobs board' is not one of"),
    "unknown call type": (_set("freight-data-intern", "callLogs", 0, "callType", "Admin"), "callType 'Admin'"),
    "a number that does not normalise": (
        _set("health-intern", "contacts", 0, "phoneNumbers", 0, "number", "5550 0100"),
        "contacts[0], phoneNumbers[0]: the phone number does not normalise to E.164",
    ),
    "a number with letters read as digits": (
        _set("health-intern", "contacts", 0, "phoneNumbers", 0, "number", "0491 570 156 mob"),
        "the phone number does not normalise to E.164",
    ),
    "a call log number that does not normalise": (
        _set("software-grad-dev", "callLogs", 1, "number", "not a number"), "callLogs[1]: the phone number",
    ),
    "a path outside its folder": (
        _set("health-intern", "snapshot", "adFile", "../job-ads/health-intern.txt"),
        "must be a .txt or .json file under job-ads/",
    ),
    "a resume path outside its folder": (
        _set("health-intern", "snapshot", "resumeFile", "job-ads/health-intern.txt"),
        "must be a .txt or .json file under resume/",
    ),
    "a missing file": (_set("health-intern", "snapshot", "adFile", "job-ads/no-such-ad.txt"),
                       "job-ads/no-such-ad.txt: is missing"),
    "an unknown format version": (lambda manifest: manifest.update(formatVersion=2), "formatVersion is 2"),
    "an unknown key": (_set("health-intern", "isDemo", False), "unknown key 'isDemo'"),
    "a misspelt optional key": (_set("health-intern", "nextStepDeu", {"day": 2}), "unknown key 'nextStepDeu'"),
    "a call log without its number": (_drop_call_number("freight-data-intern", 1), "missing required key 'number'"),
    "a blank optional text": (_set("freight-data-intern", "contacts", 0, "role", ""), "role is blank"),
    "a time that is not HH:mm": (_set("health-intern", "snapshot", "capturedAt", "time", "9:40 pm"),
                                 "is not a 24-hour HH:mm time"),
    "a day offset over a year away": (_set("health-intern", "appliedOn", "day", -2400), "day -2400 is more than"),
    "a repeated key": (_set("freight-data-intern", "key", "health-intern"), "repeated: ['health-intern']"),
    "Applied without a job ad": (_drop("bank-grad-tech", "snapshot"), "status Applied needs a job ad"),
    "a call note too short to index": (
        _append_call("insurance-data-grad", SHORT_CALL),
        f"and the platform indexes a transcript of {MINIMUM_CONTENT_LENGTH} or more",
    ),
    "two files with the same bytes": (
        _set("bank-grad-tech", "snapshot", "resumeFile", "resume/second-copy.txt"),
        "has the same bytes as resume/demo-resume.txt",
    ),
}


@pytest.mark.django_db
@pytest.mark.parametrize("case", list(FILE_REFUSALS))
def test_a_bad_file_is_refused_before_anything_is_written(administrator, media_root, tmp_path, case):
    change, message = FILE_REFUSALS[case]
    directory = copy_of_demo_data(tmp_path, change)
    if case == "two files with the same bytes":
        shutil.copyfile(directory / "resume" / "demo-resume.txt", directory / "resume" / "second-copy.txt")
    refused(media_root, owner_email=administrator.email, data_dir=directory, contains=message)


def link_directory(link, target):
    """A directory link: a symbolic link, or on Windows without the right to make one, a junction,
    which needs none. Skips the test where neither can be made."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    try:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    except (ImportError, OSError):
        pytest.skip("this machine can make neither a symbolic link nor a junction")


@pytest.mark.django_db
def test_a_path_that_resolves_outside_the_data_folder_is_refused(administrator, media_root, tmp_path):
    """The path rule alone lets through a link inside the folder that points out of it, since the
    path itself names no parent; resolving the path catches that."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "escaped-ad.txt").write_text(
        (DEMO_DATA / "job-ads" / "health-intern.txt").read_text(encoding="utf-8") + "\nOUTSIDE.\n", encoding="utf-8")
    directory = copy_of_demo_data(tmp_path, _set("health-intern", "snapshot", "adFile", "job-ads/escape/escaped-ad.txt"))
    link_directory(directory / "job-ads" / "escape", outside)
    assert (directory / "job-ads" / "escape" / "escaped-ad.txt").is_file()
    refused(media_root, owner_email=administrator.email, data_dir=directory, contains="resolves outside the data folder")


def refuse_whole_reads(monkeypatch):
    """Make any whole-file read fail loudly, so a refusal can only have come from the size check."""
    def no_read(self):
        raise AssertionError(f"{self} was read whole")

    monkeypatch.setattr(Path, "read_bytes", no_read)


@pytest.mark.django_db
def test_a_manifest_over_the_upload_ceiling_is_refused_before_it_is_read(administrator, media_root, monkeypatch):
    monkeypatch.setattr(demo_data, "MAX_UPLOAD_BYTES", 100)
    refuse_whole_reads(monkeypatch)
    refused(media_root, owner_email=administrator.email, contains=f"{MANIFEST}: is ")


@pytest.mark.django_db
def test_a_job_ad_over_the_upload_ceiling_is_refused_before_it_is_read(administrator, media_root, monkeypatch,
                                                                     tmp_path):
    directory = copy_of_demo_data(tmp_path)
    ad = directory / "job-ads" / "health-intern.txt"
    manifest_size = (directory / MANIFEST).stat().st_size
    ad.write_text(ad.read_text(encoding="utf-8") + "\nSYNTHETIC PADDING." * manifest_size, encoding="utf-8")
    ceiling = manifest_size + 1  # the manifest fits; the padded ad does not
    assert ad.stat().st_size > ceiling
    monkeypatch.setattr(demo_data, "MAX_UPLOAD_BYTES", ceiling)
    real_read_bytes = Path.read_bytes

    def read_all_but_the_ad(self):
        assert self.name != "health-intern.txt", "the oversized ad was read whole"
        return real_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", read_all_but_the_ad)
    refused(media_root, owner_email=administrator.email, data_dir=directory,
            contains=f"job-ads/health-intern.txt: is {ad.stat().st_size} bytes, over the upload ceiling")


@pytest.mark.django_db
def test_bytes_already_stored_on_the_server_refuse_the_load_and_roll_it_back(administrator, employee, media_root):
    """The upload route's duplicate check is the unique index on the content hash (the loader makes
    no unscoped read of a source row, and a scoped one could not see a copy outside the owner's
    role), so this refusal comes in the middle of the write: the applications and documents written
    before it roll back, and the files stored before it are removed. The usual cause is the demo set
    loaded already into another account. The earlier copy here is another account's upload, so it
    is no sign that the owner's account was used."""
    with (DEMO_DATA / "job-ads" / "software-grad-dev.txt").open("rb") as handle:
        stored_hash = compute_content_hash(handle)
    make_document(employee, title="Synthetic earlier copy", content_hash=stored_hash)
    message = refused(media_root, owner_email=administrator.email,
                      contains="job-ads/software-grad-dev.txt: a document with the same bytes is already stored")
    assert "into another account" in message


# --- All or nothing --------------------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("where", ["the third meeting link", "the last status change"])
def test_a_failure_midway_leaves_no_row_and_no_stored_file(administrator, media_root, monkeypatch, where):
    before = rows()
    seen = {"calls": 0, "files at the failure": None}

    def fail_on(real, nth):
        def failing(*args, **kwargs):
            seen["calls"] += 1
            if seen["calls"] == nth:
                seen["files at the failure"] = len(stored_files(media_root))
                raise RuntimeError("an injected failure")
            return real(*args, **kwargs)
        return failing

    if where == "the third meeting link":
        monkeypatch.setattr(links, "link_meeting", fail_on(links.link_meeting, 3))
    else:
        changes = sum(len(status_path(entry["status"], has_job_ad=bool(snapshot_of(entry)))) for entry in APPLICATIONS)
        monkeypatch.setattr(Application, "change_status", fail_on(Application.change_status, changes))

    with pytest.raises(RuntimeError, match="an injected failure"):
        load_demo_data(owner_email=administrator.email)

    assert seen["files at the failure"] > 0, "the failure came before any file was stored"
    assert rows() == before
    assert stored_files(media_root) == []


@pytest.mark.django_db
@pytest.mark.parametrize("failure", [PermissionError, ValueError], ids=["an OSError", "any other exception"])
def test_a_stored_file_that_cannot_be_removed_does_not_stop_the_rest(administrator, media_root, monkeypatch,
                                                                   caplog, failure):
    """The rollback still happens. The first stored file (the health intern's ad) cannot be removed,
    whatever the exception: the next (the resume) is still removed, the load's own error is the one
    raised, and the file left is named in the log."""
    from django.core.files.storage import FileSystemStorage

    real_delete = FileSystemStorage.delete

    def refuse_the_link(*args, **kwargs):
        raise RuntimeError("an injected failure")

    def refuse_the_first_delete(self, name):
        if name.endswith("health-intern.txt"):
            raise failure(name)
        return real_delete(self, name)

    monkeypatch.setattr(links, "link_meeting", refuse_the_link)
    monkeypatch.setattr(FileSystemStorage, "delete", refuse_the_first_delete)
    with pytest.raises(RuntimeError, match="an injected failure"):
        load_demo_data(owner_email=administrator.email)
    assert rows()["applications"] == rows()["documents"] == 0
    assert [Path(name).name for name in stored_files(media_root)] == ["health-intern.txt"]
    assert "these stored files could not be removed" in caplog.text
    assert "health-intern.txt" in caplog.text and "demo-resume.txt" not in caplog.text


# --- Indexing ---------------------------------------------------------------------------------------------


def provider_down(stub_ai_service, monkeypatch):
    def unavailable(texts, *, input_type=None):
        raise ProviderUnavailable("synthetic outage")

    monkeypatch.setattr(stub_ai_service, "embed", unavailable)


@pytest.mark.django_db
def test_by_default_a_document_left_unindexed_fails_the_load(administrator, media_root, stub_ai_service, monkeypatch):
    """The provider answers its health check and then fails every embedding."""
    provider_down(stub_ai_service, monkeypatch)
    message = refused(media_root, owner_email=administrator.email, contains=f"ended '{DOCUMENT_INDEXING_FAILED}'")
    assert "Indexing needs the AI provider (AI_PROVIDER) to be reachable" in message
    assert "--allow-unindexed" in message


@pytest.mark.django_db
def test_by_default_a_meeting_left_unindexed_fails_the_load(administrator, media_root, stub_ai_service, monkeypatch):
    """Only the call notes fail to embed (each holds "Who called:", which no ad or resume does), so
    every document before the first meeting is indexed and stored, and the meeting's own check is
    the one that refuses."""
    real_embed = stub_ai_service.embed

    def notes_fail(texts, *, input_type=None):
        if any("Who called:" in text for text in texts):
            raise ProviderUnavailable("synthetic outage")
        return real_embed(texts, input_type=input_type)

    monkeypatch.setattr(stub_ai_service, "embed", notes_fail)
    first = APPLICATIONS[0]
    title = call_title(first["callLogs"][0]["callType"], first["roleTitle"], first["employer"])
    message = refused(media_root, owner_email=administrator.email,
                      contains=f"The meeting {title!r} ended '{MEETING_PROCESSING_FAILED}'")
    assert "Indexing needs the AI provider (AI_PROVIDER) to be reachable" in message


@pytest.mark.django_db
def test_an_unreachable_provider_is_refused_before_anything_is_written_or_sent(
    administrator, media_root, stub_ai_service
):
    """Strict mode asks the provider's health() before taking the owner's row lock, so a provider
    that cannot be reached holds nothing and is sent nothing."""
    stub_ai_service.available = False
    stub_ai_service.detail = "synthetic: no route to the provider"
    message = refused(media_root, owner_email=administrator.email, contains="The AI provider (AI_PROVIDER) is not reachable")
    assert "synthetic: no route to the provider" in message and "--allow-unindexed" in message
    assert (stub_ai_service.embed_calls, stub_ai_service.classify_calls) == ([], [])


@pytest.mark.django_db
def test_allow_unindexed_asks_no_health_check(administrator, stub_ai_service):
    """The flag loads whatever the health check would say; this provider says unreachable and then
    embeds all the same, so everything ends indexed."""
    stub_ai_service.available = False
    report = load_demo_data(owner_email=administrator.email, allow_unindexed=True)
    assert report.applications == len(APPLICATIONS) and report.unindexed == []


@pytest.mark.django_db
def test_a_job_ad_refused_at_applied_is_a_clean_refusal(administrator, media_root, monkeypatch):
    """CR-02's job_ad_required, raised by change_status(), becomes the loader's own refusal and
    rolls everything back (here the ad is made to read as having no text)."""
    monkeypatch.setattr(Application, "has_job_ad_text", lambda self: False)
    refused(media_root, owner_email=administrator.email,
            contains=f"{APPLICATIONS[0]['key']}: cannot be marked {APPLICATION_APPLIED}, because its job ad")


def change_roles_before_the_first_link(monkeypatch, change):
    """Run ``change()`` once, just before the first link. The owner's users row is locked, so what
    can still move under a load is the roles table, which the link's re-read of the owner's role
    goes through. Written here on the test's own connection, inside the load's transaction, it stands
    for a change another session commits during the load, which a READ COMMITTED read sees the same
    way; it is also the case of a write on the loader's own connection. The load's rollback undoes it."""
    real_link = links.link_document
    done = []

    def changed_first(*args, **kwargs):
        if not done:
            done.append(change())
        return real_link(*args, **kwargs)

    monkeypatch.setattr(links, "link_document", changed_first)


@pytest.mark.django_db
def test_a_renamed_owners_role_meets_the_cannot_read_guard_and_is_a_clean_refusal(
    administrator, media_root, monkeypatch
):
    """The owner's role renamed: the re-read name is one the platform's effective roles do not
    know, so the narrowed list's own role would not read it (OwnerCannotReadError)."""
    from apps.accounts.models import Role

    change_roles_before_the_first_link(
        monkeypatch, lambda: Role.objects.filter(pk=administrator.role_id).update(role_name="Synthetic renamed role"))
    message = refused(media_root, owner_email=administrator.email,
                      contains="the linking module refused to narrow it, because the owner's role, read again "
                               "for the link, would not read it")
    assert "a change to the owner's role's row in the roles table, such as a rename" in message
    assert Role.objects.get(pk=administrator.role_id).role_name == ADMINISTRATOR_ROLE_NAME  # rolled back


@pytest.mark.django_db
def test_role_names_exchanged_meet_the_widening_guard_and_is_a_clean_refusal(
    administrator, administrator_role, employee_role, media_root, monkeypatch
):
    """The two roles' names exchanged: the owner's role row is now named Applicant, so the narrowed
    list is the Applicant role's, which Applicants read and the stored Administrator list they do not
    (NarrowingWouldWidenError)."""
    from apps.accounts.models import Role

    def exchange():
        Role.objects.filter(pk=administrator_role.pk).update(role_name="Synthetic placeholder")
        Role.objects.filter(pk=employee_role.pk).update(role_name=ADMINISTRATOR_ROLE_NAME)
        Role.objects.filter(pk=administrator_role.pk).update(role_name=APPLICANT_ROLE_NAME)

    change_roles_before_the_first_link(monkeypatch, exchange)
    message = refused(media_root, owner_email=administrator.email,
                      contains="the linking module refused to narrow it, because the owner's role, read again "
                               "for the link, would let a role read it that cannot read it now")
    assert "names exchanged between roles" in message
    assert Role.objects.get(pk=administrator_role.pk).role_name == ADMINISTRATOR_ROLE_NAME  # rolled back


@pytest.mark.django_db
def test_a_failed_classification_fails_nothing(administrator, stub_ai_service, monkeypatch):
    """FR-10's step leaves a document unclassified when the provider fails it (invariant 8); the
    load carries on and every document still ends indexed."""
    def unavailable(title, text, scheme):
        raise ProviderUnavailable("synthetic outage")

    monkeypatch.setattr(stub_ai_service, "classify_document", unavailable)
    report = load_demo_data(owner_email=administrator.email)
    assert report.unindexed == [] and not DocumentAnalysis.objects.exists()
    assert set(Document.objects.values_list("status", flat=True)) == {DOCUMENT_INDEXED}


@pytest.mark.django_db
def test_allow_unindexed_loads_the_set_and_reports_each_status(administrator, media_root, stub_ai_service, monkeypatch):
    provider_down(stub_ai_service, monkeypatch)
    out = io.StringIO()
    call_command("load_demo_data", "--owner", administrator.email, "--allow-unindexed", stdout=out)

    assert Application.objects.filter(owner=administrator).count() == len(APPLICATIONS)
    assert set(Document.objects.values_list("status", flat=True)) == {DOCUMENT_INDEXING_FAILED}
    assert set(Meeting.objects.values_list("status", flat=True)) == {MEETING_PROCESSING_FAILED}
    assert not ContentChunk.objects.exists()
    # An ad whose chunks failed still has its extracted text, so its application reaches its status.
    for entry in APPLICATIONS:
        assert Application.objects.get(role_title=entry["roleTitle"], employer=entry["employer"]).status == entry["status"]
    printed = out.getvalue()
    assert printed.count(f"{DOCUMENT_INDEXING_FAILED}: ") == len(ad_paths()) + len(resume_paths())
    assert printed.count(f"{MEETING_PROCESSING_FAILED}: ") == len(call_logs())
    assert f"{len(ad_paths()) + len(resume_paths()) + len(call_logs())} items are stored but not indexed" in printed


# --- The command ------------------------------------------------------------------------------------------


@pytest.mark.django_db
def test_the_command_needs_an_owner():
    with pytest.raises(CommandError, match="--owner"):
        call_command("load_demo_data")


@pytest.mark.django_db
def test_a_refusal_is_a_command_error_that_says_nothing_was_loaded(employee, media_root):
    make_application(employee)
    with pytest.raises(CommandError, match="already has applications.*Nothing was loaded"):
        call_command("load_demo_data", "--owner", employee.email)


@pytest.mark.django_db
def test_the_command_takes_no_other_folder(employee, tmp_path):
    """The command loads the repository's own set, the one folder the fiction-number checks cover,
    so it cannot be used as a general importer of applications and numbers that nothing has checked.
    Only the function takes a folder, for these tests."""
    with pytest.raises(CommandError, match="unrecognized arguments"):
        call_command("load_demo_data", "--owner", employee.email, "--data-dir", str(tmp_path))
    assert not Application.objects.exists()


@pytest.mark.django_db
def test_the_owners_row_is_locked_for_no_key_update_on_the_users_row_alone(employee, tmp_path):
    """Pins the lock's form in the SQL: FOR NO KEY UPDATE, of "users" only, so the roles row is not
    locked. A plain FOR UPDATE (sign-in, the role change) or another FOR NO KEY UPDATE (a second
    load, a password change) on the owner's row waits for it, and an insert elsewhere that refers to
    the owner, whose foreign-key check takes a key share lock, does not. This test shows the SQL; it
    does not run two transactions."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    directory = copy_of_demo_data(tmp_path, lambda manifest: manifest.update(
        applications=[application(manifest, "council-it-support")]))
    with CaptureQueriesContext(connection) as queries:
        load_demo_data(owner_email=employee.email, data_dir=directory)
    locks = [query["sql"] for query in queries if "FOR " in query["sql"] and 'FROM "users"' in query["sql"]]
    assert locks and all(sql.rstrip().endswith('FOR NO KEY UPDATE OF "users"') for sql in locks), locks


@pytest.mark.django_db
def test_the_function_takes_another_folder_for_the_tests(employee, tmp_path):
    directory = copy_of_demo_data(tmp_path, lambda manifest: manifest.update(
        applications=[application(manifest, "council-it-support")]))
    report = load_demo_data(owner_email=employee.email, data_dir=directory)
    assert list(Application.objects.values_list("role_title", flat=True)) == ["IT Support Officer (part-time)"]
    assert (report.prep_cards_not_loaded, report.match_scores_not_loaded) == (0, 0)


# --- The real files: no database ------------------------------------------------------------------------


def test_every_composed_call_note_clears_the_minimum_with_the_demo_sets_margin():
    """Ingestion refuses a transcript under MINIMUM_CONTENT_LENGTH (50 words), and the loader refuses
    such a note before writing; the demo set keeps every composed note at DEMO_NOTE_MINIMUM_WORDS
    (60) or more, the margin decided within the S2-6 plan."""
    assert DEMO_NOTE_MINIMUM_WORDS == 60
    notes = {call.title: length_in_tokens(call.note) for entry in plan().applications for call in entry.calls}
    assert len(notes) == len(call_logs())
    assert {title: words for title, words in notes.items() if words < DEMO_NOTE_MINIMUM_WORDS} == {}


def test_each_call_logs_own_words_clear_the_minimum_without_the_layouts_labels():
    """Each call log's own words (whoCalled, questionsAsked, outcome, nextStep) come to
    MINIMUM_CONTENT_LENGTH (50) or more by themselves, so the labels ``compose_call_note`` adds are
    not what carries a note over the platform's minimum."""
    short = {}
    for entry, call in call_logs():
        words = " ".join([call.get("whoCalled", ""), *call.get("questionsAsked", []), call.get("outcome", ""),
                          call.get("nextStep", "")])
        if length_in_tokens(words) < MINIMUM_CONTENT_LENGTH:
            short[(entry["key"], call["startedAt"]["day"])] = length_in_tokens(words)
    assert short == {}


def test_no_composed_note_reaches_the_summary_minimum():
    """A transcript of MINIMUM_SUMMARY_TRANSCRIPT_LENGTH or more has its summary requested after the
    load commits, in a background thread of the command's process (apps/meetings/summary_runner.py),
    which a command may end before. Every demo note stays under it, so the loader starts none."""
    assert max(length_in_tokens(call.note) for entry in plan().applications for call in entry.calls) < (
        MINIMUM_SUMMARY_TRANSCRIPT_LENGTH)


def test_every_ad_and_the_resume_clear_the_minimum():
    """Under MINIMUM_CONTENT_LENGTH a document is "Insufficient content" and keeps no text, so an ad
    could not take its application to Applied (C-14, "A very short ad cannot be used")."""
    for path in [*ad_paths(), *resume_paths()]:
        assert length_in_tokens((DEMO_DATA / path).read_text(encoding="utf-8")) >= MINIMUM_CONTENT_LENGTH, path


def test_the_plan_names_every_file_once_with_its_title():
    documents = plan().documents
    assert sorted(documents) == sorted([*ad_paths(), *resume_paths()])
    for entry in APPLICATIONS:
        if snapshot_of(entry):
            assert documents[snapshot_of(entry)["adFile"]].title == job_ad_title(entry["roleTitle"], entry["employer"])


def test_every_number_the_manifest_names_is_a_fiction_number():
    """Scans the manifest's number fields: every contact's phone numbers and every call log's number
    (null for a withheld caller), each normalised by the server's normaliser, against the phone's
    allow-list of ACMA fiction numbers, read from AcmaFictionNumbers.kt."""
    typed = [*(number for entry in APPLICATIONS for number in numbers_of(entry)),
             *(call["number"] for _, call in call_logs() if call["number"] is not None)]
    assert typed
    assert sorted({normalise_phone_number(number) for number in typed} - phones_allow_list()) == []


# The phone's guard's phone-like run (SyntheticDataGuard.PHONE_RUN), restated for the ASCII the
# folder holds and read line by line as the guard reads it: a digit, then digits and separators
# (brackets, dot, slash, underscore, space or tab, hyphen, or a comma followed straight by a digit),
# ending in a digit or a closing bracket.
PHONE_RUN = re.compile(r"[+(]*\d(?:[\d()./_ \t-]|,(?=\d))*\d\)?")
NOT_DIGIT_PLUS_OR_BRACKET = re.compile(r"[^\d+()]")
MINIMUM_PHONE_DIGITS = 6


def phone_offenders(text):
    """Every run of six or more digits, line by line, that does not normalise to an allow-listed
    number."""
    allowed = phones_allow_list()
    return [run for line in text.splitlines() for run in PHONE_RUN.findall(line)
            if sum(character.isdigit() for character in run) >= MINIMUM_PHONE_DIGITS
            and to_e164(NOT_DIGIT_PLUS_OR_BRACKET.sub(" ", run)) not in allowed]


def test_every_phone_like_number_in_demo_data_is_a_fiction_number():
    """Scans every file under demo-data/, the README included, line by line, for any run of six or
    more digits with the separators a number is written with, as the phone's DemoDataFilesGuardTest
    does: each must normalise, by the server's normaliser, to a number on the phone's allow-list.
    Until S2-6 only the Android guard scanned the folder; the server now reads it too. The guard's
    other checks (addresses, links, ASCII) stay the Android suite's."""
    files = sorted(path for path in DEMO_DATA.rglob("*") if path.is_file())
    assert len(files) >= 10 and DEMO_DATA / MANIFEST in files and DEMO_DATA / "README.md" in files
    offenders = {str(path.relative_to(DEMO_DATA)): phone_offenders(path.read_text(encoding="utf-8")) for path in files}
    assert {name: found for name, found in offenders.items() if found} == {}


def test_the_number_scan_sees_a_number_outside_the_allow_list():
    """The negative control: inside the reserved (02) 5550 block, so not real, but not on the list."""
    assert phone_offenders("Call (02) 5550 1234 or 0491 570 156 by 10:30.") == ["(02) 5550 1234"]


def test_the_call_types_are_the_phones():
    """The loader refuses a call type the phone would refuse, and accepts each one it accepts."""
    assert stored_values(CALL_TYPE_ENUM) == tuple(CALL_TYPE_LABELS)


# --- The format's values are the phone's -------------------------------------------------------------
# One file is read by both readers, so a value restated here that drifted from the phone's would let
# one side accept a file the other refuses.
# Read as text from DemoDataReader.kt and DemoDataFormat.kt, as test_phone_agreement.py reads the
# phone's enums. Not compared, because the server does not apply them: the prep-card folder and the
# score bounds (prep cards and match scores are not read), and the contact email shape (the server
# checks an address with the model's EmailField instead, which is stricter). The time format is
# compared by its pattern string and then by behaviour, since a DateTimeFormatter is not a regex.


def kotlin_string(literal: str) -> str:
    """A Kotlin string literal's value, for the escapes these files use (``\\\\`` and ``\\"``)."""
    return re.sub(r"\\(.)", r"\1", literal)


def reader_constant(name: str):
    match = re.search(rf'\bconst val {name}(?:: \w+)? = ("(?:[^"\\]|\\.)*"|-?\d+)\s*$', read(DEMO_READER),
                      re.MULTILINE)
    assert match, f"const val {name} not found in {DEMO_READER.name}"
    value = match.group(1)
    return kotlin_string(value[1:-1]) if value.startswith('"') else int(value)


def reader_regex(name: str) -> str:
    match = re.search(rf'\bval {name} = Regex\("((?:[^"\\]|\\.)*)"\)', read(DEMO_READER))
    assert match, f"val {name} = Regex(...) not found in {DEMO_READER.name}"
    return kotlin_string(match.group(1))


@pytest.mark.parametrize("name, ours", [
    ("MANIFEST", MANIFEST), ("FORMAT_VERSION", FORMAT_VERSION), ("AD_FOLDER", AD_FOLDER),
    ("RESUME_FOLDER", RESUME_FOLDER), ("MAX_DAY_OFFSET", MAXIMUM_DAY_OFFSET),
])
def test_each_format_constant_is_the_phones(name, ours):
    assert reader_constant(name) == ours


@pytest.mark.parametrize("name, ours", [("KEY_PATTERN", KEY_PATTERN), ("PATH_PATTERN", PATH_PATTERN)])
def test_each_format_pattern_is_the_phones(name, ours):
    """Both are matched whole on each side (Kotlin's ``matches``, Python's ``fullmatch``)."""
    assert reader_regex(name) == ours.pattern


def test_the_time_format_is_the_phones():
    """The phone parses ``HH:mm`` with a strict resolver: every 24-hour time from 00:00 to 23:59, two
    digits each side, and nothing else. The loader's pattern accepts exactly those."""
    assert re.search(r'TIME_FORMAT: DateTimeFormatter =\s*DateTimeFormatter\.ofPattern\("HH:mm"\)'
                     r'\.withResolverStyle\(ResolverStyle\.STRICT\)', read(DEMO_READER))
    every_time = {time(hour, minute).strftime("%H:%M") for hour in range(24) for minute in range(60)}
    assert all(TIME_PATTERN.fullmatch(value) for value in every_time)
    for refused_time in ("24:00", "9:40", "09:4", "09:60", "9:40 pm", "21:40:00", " 21:40", "2140"):
        assert not TIME_PATTERN.fullmatch(refused_time), refused_time


def format_records() -> dict:
    """Each data class of DemoDataFormat.kt: its required keys (no default) and optional ones."""
    source = read(DEMO_FORMAT)
    bodies = dict(re.findall(r"internal data class (\w+)\(\n(.*?)\n\)", source, re.DOTALL))
    bodies.update(re.findall(r"internal data class (\w+)\(([^\n]*)\)\s*$", source, re.MULTILINE))
    records = {}
    for name, body in bodies.items():
        fields = re.findall(r"\bval (\w+): [^=,\n]*(=)?", body)
        records[name] = ({key for key, default in fields if not default}, {key for key, default in fields if default})
    return records


@pytest.mark.parametrize("record, ours", [
    ("DemoSetFile", TOP_LEVEL_KEYS), ("ApplicationRecord", APPLICATION_KEYS), ("SnapshotRecord", SNAPSHOT_KEYS),
    ("ContactRecord", CONTACT_KEYS), ("PhoneNumberRecord", PHONE_NUMBER_KEYS), ("CallLogRecord", CALL_LOG_KEYS),
    ("RelativeDate", RELATIVE_DATE_KEYS), ("RelativeDateTime", RELATIVE_MOMENT_KEYS),
])
def test_each_records_keys_are_the_phones(record, ours):
    """Required means the Kotlin property has no default: CallLogRecord's ``number`` is required and
    may be null, as the loader reads it."""
    required, optional = ours
    assert format_records()[record] == (set(required), set(optional))


def test_the_folder_is_the_one_beside_backend():
    assert DEMO_DATA == settings.BASE_DIR.parent / "demo-data"
    assert (DEMO_DATA / MANIFEST).is_file()
