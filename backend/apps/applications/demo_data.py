"""The server's demo loader (CR-13, S2-6): the synthetic set in ``demo-data/`` into one account.

``python manage.py load_demo_data --owner <email>`` (``management/commands/load_demo_data.py``)
calls ``load_demo_data`` here; the tests call it directly. ``backend/README.md`` says how to run it.
The command always loads the repository's own ``demo-data/``, the folder the fiction-number guards
cover (C-13); only the function takes another folder, for the tests.

**Only into a database that holds no real material**: a local database, or an instance of its own,
never a second account on a hosted server. An account made with
``createsuperuser`` holds the Administrator role, which reads every document and meeting on its
server, and a real Administrator account would in turn find the demo material in its own searches.
The loader cannot see which kind of database it is in; ``backend/README.md`` says so to the person
running it.

**One copy of the set** (C-12: "The job ads, resume and call notes there are still the source for
the server-side demo corpus"). The phone's ``DemoDataReader.kt`` reads the same files, strictly,
and ``read_demo_set`` reads the manifest, the job ads and the resume as strictly: an unknown or
missing key, a value of the wrong type, a blank text, a status, source or call type outside its
list, a day offset over a year or a time that is not ``HH:mm``, a number that does not normalise, a
path outside its folder, and a file that is missing, larger than the upload ceiling, blank or not
UTF-8 each refuse the whole load, naming the file and the record. A file's size is checked before it
is read. The prep-card files are never opened, and the prep-card and match-score sections are
checked only as JSON objects (below). ``apps/applications/tests/test_demo_data.py`` holds the
format's values to ``DemoDataReader.kt`` and ``DemoDataFormat.kt``.

**What it writes**, all of it owned by the one account named, which must already exist (it never
creates an account) and must never have been used (``_refuse_a_used_account``):

- each application through ``Application.objects.create()``, as a Draft, which writes its first
  status event, then ``change_status()`` along ``status_path`` (C-13: never ``bulk_create`` or
  ``loaddata``, which write no event and normalise no number);
- its contacts and their numbers through ``Contact.objects.create()`` and
  ``PhoneNumber.objects.create()``, so the model normalises each number as typed in the file
  (C-13). Every contact in the set has a name, since the file requires one and a blank is refused,
  so the model's "Hiring Panel" default for a nameless contact never applies here;
- each job ad and the resume through the platform's own ingestion, ``ingest_and_index_document``,
  so each has its extracted text and its chunks (C-14), after the upload route's own checks that
  are functions (``read_document``); one file named by several applications is ingested once;
- each call log as a Meeting through ``ingest_meeting_transcript`` (C-05), its text composed by
  ``compose_call_note`` and checked by the meeting route's own serializer;
- every document and meeting linked to its application through ``links.link_document`` and
  ``links.link_meeting``, the job ad as ``job_ad`` and the resume as ``resume``. The loader never
  passes the narrowed list: the module re-reads the owner's role itself (C-15's row for S2-6). It
  never creates a link any other way.

**A used account is refused.** Before anything is written, and again once the owner's row is
locked, the account must hold no application, no device token and no document it uploaded. What the
check cannot see: a phone whose token row is gone, since a phone's sign-out and a revoke from the
web app delete the token, and a phone sign-in deletes the account's dead tokens (expired, idle or
ended by a password change); a document the owner uploaded that has since been narrowed out of the
owner's role, since the documents are counted through ``scoped_documents`` for that role, so the
fail-closed scan stays as it was; and any meeting, since meetings have no uploader. The second
check runs when the lock is taken, not throughout the load (below, "The owner's row lock").

**Not loaded, on purpose: prep cards and match scores.** The server has no model for either: prep
cards arrive with S6-2, match scores with the Pro phase (CR-10). Their sections are checked only as
JSON objects, or absent, counted, and named in the report; the prep-card files they name are not
opened. So the file the phone reads in full loads here unchanged.

**Visible to the owner's role only** (C-15). Every document and meeting is created with
``visible_to_roles`` set to the owner's role alone, as ``permission_scope`` reads it from the
owner's row once that row is locked, the function ``links.owner_scope`` and
``Application.has_job_ad_text`` read it with. Linking then finds each item already at that role,
leaves the row alone and re-stamps its chunks to match, which changes nothing.

**What the linking module's two guards can still catch.** Each link reads the owner's role again
(``links.owner_scope``), through the users row and the roles row it points to (``role__role_name``).
No other session can change the owner's role while the load runs: any update of the locked users
row waits for the lock, whether it comes from a route, the shell or raw SQL. Nor can one change the
items being linked, which this transaction created and which no other session can see until it
commits. What the lock does not cover is the roles table. Under READ COMMITTED each read sees what
has committed, so a change to the owner's role's row committed during the load reaches the next
link: a rename gives a name the platform's effective roles do not know, and the guard for an owner
who could not read the item refuses (``OwnerCannotReadError``); names exchanged between two roles
can make the narrowed list one that some role reads where it does not read the item's stored list,
and the guard against widening refuses (``NarrowingWouldWidenError``). A write made on the loader's
own connection, inside its transaction, would reach the guards the same way; the loader makes none.
Either refusal fails the load, and its message says which guard fired and why. Applications are
their owner's alone (C-13). No role name appears here, as a literal or an imported constant
(``apps/applications/tests/test_links.py`` scans this module).

**The status path** (``status_path``). An application is created as a Draft. One whose entry has a
job ad goes Draft, Applied, then its own status if that is not Applied, its ad linked before the
first change, as CR-02 requires (C-14). One with no ad goes straight from Draft to its own status;
an entry that says Applied with no ad is refused before anything is written, since the model would
refuse it. A Draft stays a Draft. So every application has one to three status events, by its
owner: far below the 200 an application may hold through the routes (C-13).

**Dates** are relative (``{"day": N}``, a moment adds ``"time": "HH:mm"``) and are resolved once per
load against the server's local date (``TIME_ZONE``, Australia/Melbourne). Only dates are stored: a
call's date becomes its meeting's date, and the snapshot's, prep card's and match score's moments
are checked and not stored. Each row's own times (``created_at``, a status event's ``changed_at``, a
document's ``uploaded_at``) are when the load wrote it.

**All or nothing.** The writes run in one transaction, and anything that fails rolls every row
back.

**The owner's row lock.** The owner's users row is locked for the length of that transaction with
``select_for_update(no_key=True, of=("self",))``: FOR NO KEY UPDATE, on the users row alone and not
the roles row it joins. The platform's password change, password-reset confirmation, profile
picture and lockout release lock a users row the same way; sign-in (``LoginView``, which the
phone's sign-in shares) and the role change take a plain FOR UPDATE. A FOR UPDATE and another FOR
NO KEY UPDATE on the owner's row both wait for this one, and so does any UPDATE of that row. So,
while a load runs:

- a second load into the same account waits, then finds the account used and is refused;
- a sign-in naming the account, successful or not, from the web or from a phone, waits; so a phone
  cannot be signed in during a load;
- a password change, a reset confirmation, a picture change and a role change of the owner wait;
- when the owner is an Administrator, a role change of any account waits, because the role change
  first locks every Administrator's row (FOR UPDATE on the Administrator set, ``UserRoleView`` in
  ``apps/api/views.py``), and so does releasing any account's lockout, which locks the same set FOR
  NO KEY UPDATE (``UserUnlockView``).

A row inserted elsewhere that refers to the owner does not wait: its foreign-key check takes a key
share lock, which FOR NO KEY UPDATE allows. So the used-account check, made when the lock is taken,
holds only for that moment: a web session the owner already has open can create an application or
upload a document while a load runs, and both are kept beside the demo set. The waits above are why
strict mode asks the provider's ``health()`` before taking the lock (below).

**Stored files.** The one thing outside the database is each ingested document's stored original
under ``MEDIA_ROOT``, which a rollback does not remove. A load that fails removes the files it
stored: the platform's ingestion removes its own file when it fails, and the loader removes every
file it had stored so far, through the file's own storage, once the transaction has rolled back,
going on to the next if one cannot be removed and logging the names of any left. The empty
``documents/<uuid>/`` folders are left, as the platform's own clean-up leaves them. A load that is
interrupted rather than failing, by Ctrl-C while a file is being ingested or by a killed process,
can leave a stored file that no row refers to, which nothing serves. Demo file names carry nothing
personal.

**Indexing.** Ingestion reports a provider failure as an outcome, not an exception: the document or
meeting is stored with the status that says so ("Indexing failed", "Partially indexed", "Processing
failed"). In strict mode, the default, the loader first asks the provider's ``health()`` and refuses
at once, before the lock, if it is not reachable, so that an unreachable provider does not hold the
owner's row through every attempt of every item. The check is only as wide as ``health()``: the
Anthropic provider's asks Claude and not Voyage, so an embedding service that is down is found at
the first item, and a provider that fails after answering still holds the row while each item is
tried. Then the load fails at the first item that does not end Indexed, saying that the AI provider
must be reachable. ``allow_unindexed=True`` (``--allow-unindexed``) asks no ``health()``, loads
anyway, and the report lists each item's status. A job ad left without extracted text still cannot
take its application to Applied, and fails the load either way. A classification that fails never
fails a load: the platform's ingestion leaves that document unclassified (invariant 8).

**No unscoped read of a source row.** ``apps/api/tests/test_source_rows_fail_closed.py`` treats this
package as request-serving, so nothing here reads ``Document``, ``Meeting`` or ``ContentChunk``
through their managers: the duplicate-content check the upload route makes with one is left to the
unique index on the content hash, which the route relies on too when two uploads race.
"""

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

import apps.ai
from apps.api.permissions import role_holds
from apps.api.serializers import DocumentUploadSerializer, MeetingIngestSerializer
from apps.applications import links
from apps.applications.models import JOB_AD_REQUIRED_CODE, Application, Contact, PhoneNumber
from apps.applications.phone_numbers import normalise_phone_number
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_DRAFT,
    APPLICATION_NEXT_STEP_MAX_LENGTH,
    APPLICATION_NOTES_MAX_LENGTH,
    APPLICATION_SOURCE_VALUES,
    APPLICATION_STATUS_VALUES,
    CONTRIBUTE_CONTENT_PERMISSION,
    DOCUMENT_INDEXED,
    MAX_UPLOAD_BYTES,
    MAXIMUM_APPLICATIONS_PER_OWNER,
    MAXIMUM_CONTACTS_PER_APPLICATION,
    MAXIMUM_MEETINGS_PER_APPLICATION,
    MAXIMUM_PHONE_NUMBERS_PER_CONTACT,
    MEETING_INDEXED,
    MINIMUM_CONTENT_LENGTH,
)
from apps.ingestion.chunking import length_in_tokens
from apps.ingestion.documents import ingest_and_index_document
from apps.ingestion.errors import OversizedArchiveContentError
from apps.ingestion.meetings import ingest_meeting_transcript
from apps.ingestion.signatures import compute_content_hash, read_file_signature
from apps.retrieval.scoping import permission_scope, scoped_documents

logger = logging.getLogger(__name__)

# --- The file format: the phone's DemoDataReader.kt, restated -------------------------------------

# The set's index file, relative to the data folder, and the one version of it this code reads.
MANIFEST = "demo-set.json"
FORMAT_VERSION = 1
# The folder each kind of file must sit under, and the shape every path must have: lower case,
# relative to the data folder, a .txt or .json file. The phone's AD_FOLDER, RESUME_FOLDER and
# PATH_PATTERN; its prep-card folder is not read here.
AD_FOLDER = "job-ads/"
RESUME_FOLDER = "resume/"
PATH_PATTERN = re.compile(r"[a-z0-9-]+(/[a-z0-9-]+)*\.(txt|json)")
# An application's key: lower-case letters, digits and single hyphens (the phone's KEY_PATTERN).
KEY_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# A moment's wall-clock time, 24-hour HH:mm, strictly (the phone's TIME_FORMAT).
TIME_PATTERN = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
# A day offset further from the load date than this is a typo, such as -240 for -24.
MAXIMUM_DAY_OFFSET = 366
BYTE_ORDER_MARK = "\ufeff"

# What a call turned out to be: the phone's CallType stored values, spelled as it stores them
# (``test_demo_data.py`` holds them to CallType.kt), each with the words a meeting's title and note
# use for it. Nothing stores a call type on the server: S6-4 decides whether the after-call record
# keeps one, and moves this list to apps/core/constants.py if it does.
CALL_TYPE_LABELS = {
    "admin": "Admin call",
    "screen": "Screening call",
    "interview": "Interview call",
    "other": "Call",
}

# The keys of each record, as DemoDataFormat.kt declares them: required, then optional.
TOP_LEVEL_KEYS = (("formatVersion", "applications"), ())
APPLICATION_KEYS = (
    ("key", "roleTitle", "employer", "status"),
    ("roleType", "source", "sourceUrl", "appliedOn", "closesOn", "nextStep", "nextStepDue",
     "resumeVersionLabel", "notes", "snapshot", "contacts", "prepCard", "matchScore", "callLogs"),
)
SNAPSHOT_KEYS = (("adFile", "capturedAt"), ("resumeFile",))
CONTACT_KEYS = (("name",), ("organisation", "role", "email", "phoneNumbers"))
PHONE_NUMBER_KEYS = (("number",), ("label",))
CALL_LOG_KEYS = (
    ("number", "startedAt", "callType"),
    ("whoCalled", "questionsAsked", "outcome", "nextStep", "nextStepDue"),
)
RELATIVE_DATE_KEYS = (("day",), ())
RELATIVE_MOMENT_KEYS = (("day", "time"), ())

# --- What the loader writes ------------------------------------------------------------------------

# A document's department: the upload route's own default when a request names none, so FR-10's
# classifier treats a demo document as it treats any upload, and may fill it (D-105).
DEMO_DOCUMENT_DEPARTMENT = ""

NOT_LOADED_MESSAGE = (
    "Not loaded, on purpose: {prep_cards} prep cards and {match_scores} match scores. The server "
    "has no model for prep cards until S6-2, or for match scores until the Pro phase (CR-10)."
)


class DemoLoadError(Exception):
    """A load refused or failed with nothing left behind: no row, and no stored file the loader
    could remove. The message names what was wrong and is safe to print: it never repeats a phone
    number, and every other value it may name comes from the demo files, the command line, the
    account's own address or the provider's health report."""


def _fail(where: str, problem: str):
    raise DemoLoadError(f"{where}: {problem}")


# --- Reading the set -------------------------------------------------------------------------------


class _Record:
    """One JSON object of the manifest, read as strictly as the phone's ``strictJson`` reads it:
    every required key present, no key it does not know, each value of its declared type. A key
    the phone declares nullable may be ``null``, which is read as absent."""

    def __init__(self, value, at: str, keys):
        required, optional = keys
        if not isinstance(value, dict):
            _fail(at, "must be a JSON object")
        unknown = sorted(set(value) - set(required) - set(optional))
        if unknown:
            _fail(at, f"unknown key {', '.join(repr(key) for key in unknown)}")
        missing = [key for key in required if key not in value]
        if missing:
            _fail(at, f"missing required key {', '.join(repr(key) for key in missing)}")
        self.value = value
        self.at = at

    def text(self, key: str) -> str:
        value = self.value.get(key)
        if not isinstance(value, str):
            _fail(self.at, f"{key} must be text")
        if not value.strip():
            _fail(self.at, f"{key} is blank")
        return value

    def optional_text(self, key: str) -> str:
        """The text, or "" when it is absent or ``null``: the server's convention for text not
        recorded. A present text must not be blank (the phone's rule: leave it out instead)."""
        value = self.value.get(key)
        if value is None:
            return ""
        if not isinstance(value, str):
            _fail(self.at, f"{key} must be text")
        if not value.strip():
            _fail(self.at, f"{key} is blank; leave it out instead")
        return value

    def texts(self, key: str) -> list[str]:
        value = self.value.get(key, [])
        if not isinstance(value, list):
            _fail(self.at, f"{key} must be a list")
        for index, item in enumerate(value):
            if not isinstance(item, str) or not item.strip():
                _fail(self.at, f"{key}[{index}] is blank or not text")
        return list(value)

    def records(self, key: str, keys) -> list["_Record"]:
        value = self.value.get(key, [])
        if not isinstance(value, list):
            _fail(self.at, f"{key} must be a list")
        return [_Record(item, f"{self.at}, {key}[{index}]", keys) for index, item in enumerate(value)]

    def optional_record(self, key: str, keys) -> "_Record | None":
        value = self.value.get(key)
        return None if value is None else _Record(value, f"{self.at}, {key}", keys)

    def present_object(self, key: str) -> bool:
        """Whether a section the server does not load is there: a JSON object, or absent or null."""
        value = self.value.get(key)
        if value is not None and not isinstance(value, dict):
            _fail(self.at, f"{key} must be a JSON object")
        return value is not None

    def date(self, key: str, today: date) -> date | None:
        record = self.optional_record(key, RELATIVE_DATE_KEYS)
        return None if record is None else today + timedelta(days=record.day())

    def moment(self, key: str, today: date) -> date:
        """A required moment's local date; its time is checked and not kept (the module docstring,
        "Dates")."""
        record = _Record(self.value.get(key), f"{self.at}, {key}", RELATIVE_MOMENT_KEYS)
        day = record.day()
        time = record.value["time"]
        if not isinstance(time, str) or not TIME_PATTERN.fullmatch(time):
            _fail(record.at, f"time {time!r} is not a 24-hour HH:mm time")
        return today + timedelta(days=day)

    def day(self) -> int:
        value = self.value["day"]
        if isinstance(value, bool) or not isinstance(value, int):
            _fail(self.at, "day must be a whole number")
        if abs(value) > MAXIMUM_DAY_OFFSET:
            _fail(self.at, f"day {value} is more than {MAXIMUM_DAY_OFFSET} days from the load date")
        return value


@dataclass(frozen=True)
class PlannedNumber:
    typed: str  # as the file writes it; PhoneNumber.save() normalises it again
    e164: str
    label: str


@dataclass(frozen=True)
class PlannedContact:
    name: str
    organisation: str
    role: str
    email: str
    numbers: tuple[PlannedNumber, ...]


@dataclass(frozen=True)
class PlannedCall:
    title: str
    meeting_date: date
    note: str


@dataclass(frozen=True)
class PlannedDocument:
    path: str  # relative to the data folder, as the manifest names it
    title: str
    content: bytes
    file_format: str
    content_hash: str

    @property
    def file_name(self) -> str:
        return Path(self.path).name


@dataclass(frozen=True)
class PlannedApplication:
    key: str
    fields: dict  # the Application fields other than owner and status
    status: str  # the status the demo entry ends at
    job_ad: str | None  # the path of its job ad, or None
    resume: str | None  # the path of the resume it was sent with, or None
    contacts: tuple[PlannedContact, ...]
    calls: tuple[PlannedCall, ...]

    @property
    def document_links(self) -> list[tuple[str, str]]:
        """``(kind, path)`` for each document linked to it: the job ad, then the resume."""
        linked = [(APPLICATION_DOCUMENT_JOB_AD, self.job_ad), (APPLICATION_DOCUMENT_RESUME, self.resume)]
        return [(kind, path) for kind, path in linked if path is not None]


@dataclass(frozen=True)
class DemoSetPlan:
    """The whole set, read and checked, ready to write: nothing in it needs the database."""

    applications: tuple[PlannedApplication, ...]
    documents: dict  # path -> PlannedDocument, each file once
    prep_cards: int  # sections present and not loaded
    match_scores: int


def default_data_directory() -> Path:
    """The repository root's ``demo-data/``, beside ``backend/``."""
    return Path(settings.BASE_DIR).parent / "demo-data"


def resolve_data_directory(data_dir=None) -> Path:
    """The data folder, resolved, refused if it holds no manifest."""
    directory = Path(default_data_directory() if data_dir is None else data_dir).resolve()
    if not (directory / MANIFEST).is_file():
        raise DemoLoadError(f"{directory}: there is no {MANIFEST} in this folder.")
    return directory


def _decode(where: str, content: bytes) -> str:
    """Strict UTF-8, without a leading byte-order mark, as the phone's reader decodes a file."""
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        _fail(where, "is not valid UTF-8")
    return text.removeprefix(BYTE_ORDER_MARK)


def _refuse_constant(name):
    raise ValueError(f"{name} is not a JSON number")


def _check_path(at: str, field_name: str, path, folder: str) -> None:
    """The phone's path rule (``checkedPath``), applied to every reference, including a file another
    reference has already read: a ``.txt`` or ``.json`` path in lower case, relative to the data
    folder, under ``folder``."""
    if not isinstance(path, str) or not PATH_PATTERN.fullmatch(path) or not path.startswith(folder):
        _fail(at, f"{field_name} {path!r} must be a .txt or .json file under {folder}, in lower case, "
                  f"relative to the data folder")


def _read_bounded(where: str, full: Path) -> bytes:
    """A file's bytes, its size checked first against the upload ceiling, the most the platform
    takes in one file, so that nothing larger is read into memory whole."""
    size = full.stat().st_size
    if size > MAX_UPLOAD_BYTES:
        _fail(where, f"is {size} bytes, over the upload ceiling of {MAX_UPLOAD_BYTES} bytes")
    return full.read_bytes()


def _read_file(directory: Path, at: str, field_name: str, path, folder: str) -> bytes:
    """The bytes of a file the manifest names, after the phone's path rule and one more: the path,
    resolved, must stay inside the data folder, so a link inside it pointing elsewhere is refused
    too. A missing file, one over the upload ceiling and one that is blank are refused."""
    _check_path(at, field_name, path, folder)
    full = (directory / path).resolve()
    if not full.is_relative_to(directory):
        _fail(at, f"{field_name} {path!r} resolves outside the data folder")
    if not full.is_file():
        _fail(path, "is missing")
    content = _read_bounded(path, full)
    if not _decode(path, content).strip():
        _fail(path, "is blank")
    return content


def _clean(at: str, instance, exclude):
    """The model's own field checks, on an unsaved instance: lengths, choices, address shapes."""
    try:
        instance.clean_fields(exclude=exclude)
    except ValidationError as error:
        _fail(at, "; ".join(f"{name}: {' '.join(messages)}" for name, messages in error.message_dict.items()))


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "?", "!")) else f"{text}."


def compose_call_note(*, role_title: str, employer: str, call_type: str, who_called: str = "",
                      questions=(), outcome: str = "", next_step: str = "",
                      next_step_due: date | None = None) -> str:
    """A call log's fields as the plain-text notes a student would keep, the meeting's transcript:

    ``<label> about the <role> role at <employer>.``, then ``Who called: ...``, ``Questions they
    asked:`` with one ``- `` line each, ``Outcome: ...`` and ``Next step: ... Due <YYYY-MM-DD>.``,
    each only when the call log has it. No phone number: a withheld caller is in ``whoCalled``'s
    own words, and a known one is on the application's contact already."""
    lines = [f"{CALL_TYPE_LABELS[call_type]} about the {role_title} role at {employer}."]
    if who_called:
        lines.append(f"Who called: {_sentence(who_called)}")
    if questions:
        lines.append("Questions they asked:")
        lines.extend(f"- {question.strip()}" for question in questions)
    if outcome:
        lines.append(f"Outcome: {_sentence(outcome)}")
    due = f" Due {next_step_due.isoformat()}." if next_step_due else ""
    if next_step:
        lines.append(f"Next step: {_sentence(next_step)}{due}")
    elif due:
        lines.append(f"Next step:{due}")
    return "\n".join(lines)


def call_title(call_type: str, role_title: str, employer: str) -> str:
    """A demo meeting's title, for example "Screening call: Digital Health Intern, Example Health
    Network"."""
    return f"{CALL_TYPE_LABELS[call_type]}: {role_title}, {employer}"


def job_ad_title(role_title: str, employer: str) -> str:
    return f"Job ad: {role_title}, {employer}"


def resume_title(path: str) -> str:
    return f"Resume: {Path(path).stem}"


def _route_errors(serializer) -> str:
    return "; ".join(f"{name}: {' '.join(str(message) for message in messages)}"
                     for name, messages in serializer.errors.items())


def read_document(directory: Path, at: str, field_name: str, path: str, folder: str, title: str,
                  visible_to_roles) -> PlannedDocument:
    """A job ad or the resume, read and put through the upload route's own checks that are
    functions (``DocumentsView.post``): the size ceiling, checked here on the file before it is
    read (``_read_bounded``), then the file signature, the request's field shapes through
    ``DocumentUploadSerializer``, and that the uploader's role is in the visibility (D-29). The
    route's contribute permission is checked for the owner under the lock (``load_demo_data``), its
    duplicate check is the unique index (the module docstring), and its throttle and in-flight slot
    belong to requests and to the server process, which a command is not."""
    content = _read_file(directory, at, field_name, path, folder)
    upload = SimpleUploadedFile(Path(path).name, content, content_type="text/plain")
    try:
        file_format = read_file_signature(upload)
    except OversizedArchiveContentError:
        _fail(path, "declares more decompressed content than the platform's parsers may inflate")
    if file_format is None:
        _fail(path, "is not one of the platform's accepted formats, judged by its content")
    serializer = DocumentUploadSerializer(data={
        "file": upload, "title": title, "department": DEMO_DOCUMENT_DEPARTMENT,
        "visible_to_roles": list(visible_to_roles),
    })
    if not serializer.is_valid():
        _fail(path, f"the upload route would refuse it: {_route_errors(serializer)}")
    if not set(visible_to_roles) <= set(serializer.validated_data["visible_to_roles"]):
        _fail(path, "the upload route would refuse a visibility that leaves out the uploader's role")
    return PlannedDocument(path=path, title=serializer.validated_data["title"], content=content,
                           file_format=file_format, content_hash=compute_content_hash(upload))


def _read_numbers(contact: _Record) -> tuple[PlannedNumber, ...]:
    numbers = contact.records("phoneNumbers", PHONE_NUMBER_KEYS)
    if len(numbers) > MAXIMUM_PHONE_NUMBERS_PER_CONTACT:
        _fail(contact.at, f"has {len(numbers)} phone numbers; a contact holds {MAXIMUM_PHONE_NUMBERS_PER_CONTACT} at most")
    planned = []
    for number in numbers:
        typed = number.text("number")
        try:
            e164 = normalise_phone_number(typed)
        except ValidationError as error:
            # The normaliser's message never repeats the number, so this one does not either.
            _fail(number.at, f"the phone number does not normalise to E.164 ({error.messages[0]})")
        if e164 in {earlier.e164 for earlier in planned}:
            _fail(number.at, "is the same number as an earlier one on this contact")
        label = number.optional_text("label")
        _clean(number.at, PhoneNumber(e164=e164, label=label), exclude=["id", "contact"])
        planned.append(PlannedNumber(typed=typed, e164=e164, label=label))
    return tuple(planned)


def _read_call(call: _Record, role_title: str, employer: str, today: date, visible_to_roles) -> PlannedCall:
    number = call.value["number"]
    if number is not None:
        if not isinstance(number, str):
            _fail(call.at, "number must be text, or null for a withheld caller")
        try:
            normalise_phone_number(number)
        except ValidationError as error:
            _fail(call.at, f"the phone number does not normalise to E.164 ({error.messages[0]})")
    call_type = call.text("callType")
    if call_type not in CALL_TYPE_LABELS:
        _fail(call.at, f"callType {call_type!r} is not one of {list(CALL_TYPE_LABELS)}")
    meeting_date = call.moment("startedAt", today)
    note = compose_call_note(
        role_title=role_title, employer=employer, call_type=call_type,
        who_called=call.optional_text("whoCalled"), questions=call.texts("questionsAsked"),
        outcome=call.optional_text("outcome"), next_step=call.optional_text("nextStep"),
        next_step_due=call.date("nextStepDue", today),
    )
    words = length_in_tokens(note)
    if words < MINIMUM_CONTENT_LENGTH:
        _fail(call.at, f"its notes come to {words} words, and the platform indexes a transcript of "
                       f"{MINIMUM_CONTENT_LENGTH} or more (MINIMUM_CONTENT_LENGTH)")
    title = call_title(call_type, role_title, employer)
    serializer = MeetingIngestSerializer(data={
        "title": title, "meeting_date": meeting_date, "transcript_text": note,
        "visible_to_roles": list(visible_to_roles),
    })
    if not serializer.is_valid():
        _fail(call.at, f"the meeting route would refuse it: {_route_errors(serializer)}")
    return PlannedCall(title=serializer.validated_data["title"], meeting_date=meeting_date, note=note)


def _read_application(record: _Record, directory: Path, today: date, visible_to_roles, documents: dict):
    status = record.text("status")
    if status not in APPLICATION_STATUS_VALUES:
        _fail(record.at, f"status {status!r} is not one of {list(APPLICATION_STATUS_VALUES)}")
    source = record.optional_text("source")
    if source and source not in APPLICATION_SOURCE_VALUES:
        _fail(record.at, f"source {source!r} is not one of {list(APPLICATION_SOURCE_VALUES)}")
    fields = {
        "role_title": record.text("roleTitle"),
        "employer": record.text("employer"),
        "role_type": record.optional_text("roleType"),
        "source": source,
        "source_url": record.optional_text("sourceUrl"),
        "applied_on": record.date("appliedOn", today),
        "closes_on": record.date("closesOn", today),
        "next_step": record.optional_text("nextStep"),
        "next_step_due": record.date("nextStepDue", today),
        "resume_version_label": record.optional_text("resumeVersionLabel"),
        "notes": record.optional_text("notes"),
    }
    # The routes' limits on the two long texts (C-13, ruling 5), then the model's own field checks.
    if len(fields["notes"]) > APPLICATION_NOTES_MAX_LENGTH:
        _fail(record.at, f"notes is longer than {APPLICATION_NOTES_MAX_LENGTH} characters")
    if len(fields["next_step"]) > APPLICATION_NEXT_STEP_MAX_LENGTH:
        _fail(record.at, f"nextStep is longer than {APPLICATION_NEXT_STEP_MAX_LENGTH} characters")
    _clean(record.at, Application(status=status, **fields), exclude=["id", "owner"])

    job_ad = resume = None
    snapshot = record.optional_record("snapshot", SNAPSHOT_KEYS)
    if snapshot is not None:
        snapshot.moment("capturedAt", today)
        job_ad = snapshot.text("adFile")
        _check_path(snapshot.at, "adFile", job_ad, AD_FOLDER)
        if job_ad not in documents:
            documents[job_ad] = read_document(directory, snapshot.at, "adFile", job_ad, AD_FOLDER,
                                              job_ad_title(fields["role_title"], fields["employer"]),
                                              visible_to_roles)
        resume = snapshot.optional_text("resumeFile") or None
        if resume is not None:
            _check_path(snapshot.at, "resumeFile", resume, RESUME_FOLDER)
        if resume is not None and resume not in documents:
            documents[resume] = read_document(directory, snapshot.at, "resumeFile", resume, RESUME_FOLDER,
                                              resume_title(resume), visible_to_roles)
    if status == APPLICATION_APPLIED and job_ad is None:
        _fail(record.at, "status Applied needs a job ad (CR-02): give it a snapshot with an adFile")

    contacts = []
    contact_records = record.records("contacts", CONTACT_KEYS)
    if len(contact_records) > MAXIMUM_CONTACTS_PER_APPLICATION:
        _fail(record.at, f"has {len(contact_records)} contacts; an application holds "
                         f"{MAXIMUM_CONTACTS_PER_APPLICATION} at most")
    for contact in contact_records:
        planned = PlannedContact(
            name=contact.text("name"), organisation=contact.optional_text("organisation"),
            role=contact.optional_text("role"), email=contact.optional_text("email"),
            numbers=_read_numbers(contact),
        )
        _clean(contact.at, Contact(name=planned.name, organisation=planned.organisation, role=planned.role,
                                   email=planned.email), exclude=["id", "application"])
        contacts.append(planned)

    calls = [_read_call(call, fields["role_title"], fields["employer"], today, visible_to_roles)
             for call in record.records("callLogs", CALL_LOG_KEYS)]
    if len(calls) > MAXIMUM_MEETINGS_PER_APPLICATION:
        _fail(record.at, f"has {len(calls)} call logs; an application links "
                         f"{MAXIMUM_MEETINGS_PER_APPLICATION} meetings at most")
    return PlannedApplication(
        key=record.value["key"], fields=fields, status=status, job_ad=job_ad, resume=resume,
        contacts=tuple(contacts), calls=tuple(calls),
    )


def read_demo_set(directory: Path, *, today: date, visible_to_roles) -> DemoSetPlan:
    """Read and check the whole set in ``directory`` without touching the database.

    ``today`` resolves the relative dates; ``visible_to_roles`` is the visibility the documents and
    meetings will be created with, which the upload and meeting routes' serializers check. Raises
    ``DemoLoadError`` at the first problem, naming the file and the record."""
    directory = Path(directory).resolve()  # so that a resolved file path can be compared with it
    manifest = directory / MANIFEST
    if not manifest.is_file():
        _fail(MANIFEST, "is missing")
    try:
        data = json.loads(_decode(MANIFEST, _read_bounded(MANIFEST, manifest)), parse_constant=_refuse_constant)
    except ValueError as error:  # JSONDecodeError is a ValueError, and so is _refuse_constant's
        _fail(MANIFEST, f"is not valid JSON ({error})")
    # The version first, so a file of another version is refused as that, whatever else changed.
    if isinstance(data, dict) and "formatVersion" in data:
        version = data["formatVersion"]
        if isinstance(version, bool) or version != FORMAT_VERSION:
            _fail(MANIFEST, f"formatVersion is {version!r}; this loader reads version {FORMAT_VERSION}")
    top = _Record(data, MANIFEST, TOP_LEVEL_KEYS)
    raw_applications = top.value["applications"]
    if not isinstance(raw_applications, list) or not raw_applications:
        _fail(MANIFEST, "applications must be a list that is not empty")
    if len(raw_applications) > MAXIMUM_APPLICATIONS_PER_OWNER:
        _fail(MANIFEST, f"holds {len(raw_applications)} applications; an owner holds "
                        f"{MAXIMUM_APPLICATIONS_PER_OWNER} at most")

    records = []
    for index, raw in enumerate(raw_applications):
        key = raw.get("key") if isinstance(raw, dict) else None
        record = _Record(raw, f"{MANIFEST}, application {index} ({key!r})", APPLICATION_KEYS)
        if not KEY_PATTERN.fullmatch(record.text("key")):
            _fail(record.at, "key must be lower-case letters, digits and hyphens")
        records.append(record)
    keys = Counter(record.value["key"] for record in records)
    repeated = sorted(key for key, count in keys.items() if count > 1)
    if repeated:
        _fail(MANIFEST, f"application keys must be unique; repeated: {repeated}")

    documents: dict = {}
    applications = []
    prep_cards = match_scores = 0
    for record in records:
        applications.append(_read_application(record, directory, today, visible_to_roles, documents))
        prep_cards += record.present_object("prepCard")
        match_scores += record.present_object("matchScore")

    # The platform stores one document per content (FR-08's duplicate check), so two files with the
    # same bytes would refuse the second at the unique index: refused here instead, before writing.
    by_hash: dict = {}
    for document in documents.values():
        if document.content_hash in by_hash:
            _fail(document.path, f"has the same bytes as {by_hash[document.content_hash]}, and the "
                                 f"platform stores one document per content")
        by_hash[document.content_hash] = document.path
    return DemoSetPlan(applications=tuple(applications), documents=documents, prep_cards=prep_cards,
                       match_scores=match_scores)


def status_path(target: str, *, has_job_ad: bool) -> list[str]:
    """The statuses an application created as a Draft is moved through, in order, to reach
    ``target`` (the module docstring, "The status path"): through Applied when it has a job ad,
    straight to ``target`` when it has none, nothing for a Draft."""
    if target == APPLICATION_DRAFT:
        return []
    if has_job_ad and target != APPLICATION_APPLIED:
        return [APPLICATION_APPLIED, target]
    return [target]


# --- Writing it ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LoadedItem:
    """A document or meeting the load created, and the status its ingestion ended with."""

    title: str
    status: str
    path: str = ""  # a document's file, relative to the data folder; "" for a meeting


@dataclass
class DemoLoadReport:
    owner_email: str
    prep_cards_not_loaded: int
    match_scores_not_loaded: int
    applications: int = 0
    contacts: int = 0
    phone_numbers: int = 0
    status_events: int = 0
    documents: list = field(default_factory=list)  # LoadedItem, in the order ingested
    meetings: list = field(default_factory=list)
    document_links: Counter = field(default_factory=Counter)  # by kind
    meeting_links: int = 0

    @property
    def unindexed(self) -> list:
        return ([item for item in self.documents if item.status != DOCUMENT_INDEXED]
                + [item for item in self.meetings if item.status != MEETING_INDEXED])

    def lines(self) -> list[str]:
        """What the command prints."""
        lines = [
            f"Loaded the demo set into {self.owner_email}: {self.applications} applications, "
            f"{self.contacts} contacts, {self.phone_numbers} phone numbers and {self.status_events} "
            f"status events.",
            f"Documents ({len(self.documents)}), visible to the owner's role only:",
            *(f"  {item.status}: {item.title} ({item.path})" for item in self.documents),
            f"Meetings ({len(self.meetings)}), visible to the owner's role only:",
            *(f"  {item.status}: {item.title}" for item in self.meetings),
            f"Links: {self.document_links[APPLICATION_DOCUMENT_JOB_AD]} job ads, "
            f"{self.document_links[APPLICATION_DOCUMENT_RESUME]} resumes and {self.meeting_links} meetings.",
        ]
        if self.unindexed:
            lines.append(
                f"{len(self.unindexed)} items are stored but not indexed, so search and the assistant "
                f"do not find them. A document can be reprocessed from its page once the AI provider "
                f"is reachable; a meeting cannot."
            )
        lines.append(NOT_LOADED_MESSAGE.format(prep_cards=self.prep_cards_not_loaded,
                                               match_scores=self.match_scores_not_loaded))
        return lines


def _is_active(user) -> bool:
    """An account the loader may write into. The platform has no ``is_active`` column (its users
    keep ``AbstractBaseUser``'s attribute, always True): an account is retired by making its
    password unusable (D-89), which is also how password reset and device tokens judge one."""
    return bool(user.is_active and user.has_usable_password())


def _active_owner(owner_email):
    address = owner_email.strip() if isinstance(owner_email, str) else ""
    try:
        validate_email(address)
    except ValidationError:
        raise DemoLoadError(f"--owner {address!r} is not an email address.") from None
    owner = get_user_model().objects.filter(email=address.lower()).first()
    if owner is None:
        raise DemoLoadError(
            f"No account has the address {address}. The loader never creates an account: create it "
            f"first (backend/README.md), then load the demo set into it."
        )
    if not _is_active(owner):
        raise DemoLoadError(f"The account {owner.email} is retired (its password is unusable, D-89).")
    return owner


def _refuse_a_used_account(owner, role_name: str):
    """Refuse an account that has been used: one holding an application, a device token, or a
    document it uploaded that its role, ``role_name``, reads (the module docstring, "A used account
    is refused")."""
    if Application.objects.filter(owner_id=owner.pk).exists():
        signal = "it already has applications"
    elif owner.device_tokens.exists():
        signal = "a phone has been signed in to it"
    elif scoped_documents(role_name=role_name).filter(uploaded_by_id=owner.pk).exists():
        signal = "it has uploaded documents"
    else:
        return
    raise DemoLoadError(
        f"{owner.email} has been used: {signal}. The demo set loads only into an account that has "
        f"never been used."
    )


def provider_unreachable() -> str | None:
    """Why the AI provider cannot be used now, or None when its ``health()`` says it can. Asked
    through ``apps.ai.get_ai_service`` at call time, as ingestion asks for it."""
    health = apps.ai.get_ai_service().health()
    return None if health.available else (health.detail or "it reports itself unavailable")


def _not_indexed(what: str, status: str, detail: str) -> DemoLoadError:
    return DemoLoadError(
        f"{what} ended {status!r}, not indexed{f' ({detail})' if detail else ''}. Indexing needs the AI "
        f"provider (AI_PROVIDER) to be reachable: check it and load again, or pass --allow-unindexed "
        f"to load the set with each item's status reported."
    )


def _ingest_document(document: PlannedDocument, owner, scope, *, allow_unindexed, stored, report):
    upload = SimpleUploadedFile(document.file_name, document.content, content_type="text/plain")
    try:
        outcome = ingest_and_index_document(
            uploaded_file=upload, file_format=document.file_format, content_hash=document.content_hash,
            title=document.title, department=DEMO_DOCUMENT_DEPARTMENT, visible_to_roles=scope,
            uploaded_by=owner,
        )
    except IntegrityError as error:
        # Ingestion has rolled its savepoint back and removed its own file. The unique index on the
        # content hash is the upload route's duplicate check (the module docstring).
        constraint = getattr(getattr(error.__cause__, "diag", None), "constraint_name", None) or str(error)
        if "content_hash" not in constraint:
            raise
        raise DemoLoadError(
            f"{document.path}: a document with the same bytes is already stored on this server, and "
            f"the platform keeps one copy of each (FR-08). The demo set is probably loaded already, "
            f"into another account."
        ) from error
    # Stored under MEDIA_ROOT now, whatever its status: removed again if the load rolls back.
    stored.append((outcome.document.file_path.storage, outcome.document.file_path.name))
    report.documents.append(LoadedItem(title=document.title, status=outcome.document.status, path=document.path))
    if outcome.document.status != DOCUMENT_INDEXED and not allow_unindexed:
        raise _not_indexed(document.path, outcome.document.status, outcome.detail)
    return outcome.document


def _ingest_call(call: PlannedCall, scope, *, allow_unindexed, report):
    outcome = ingest_meeting_transcript(title=call.title, meeting_date=call.meeting_date,
                                        transcript_text=call.note, visible_to_roles=scope)
    report.meetings.append(LoadedItem(title=call.title, status=outcome.meeting.status))
    if outcome.meeting.status != MEETING_INDEXED and not allow_unindexed:
        raise _not_indexed(f"The meeting {call.title!r}", outcome.meeting.status, outcome.detail)
    return outcome.meeting


def _link(link, application, target, *args):
    """Link through ``links.py``, turning its two refusals into the loader's own, each saying what
    the guard found and what can cause it during a load (the module docstring, "What the linking
    module's two guards can still catch")."""
    try:
        return link(application, target, *args)
    except links.OwnerCannotReadError as error:
        raise DemoLoadError(
            f"{target}: the linking module refused to narrow it, because the owner's role, read again "
            f"for the link, would not read it. The owner's row is locked during a load, so the likely "
            f"cause is a change to the owner's role's row in the roles table, such as a rename, "
            f"committed while the load ran."
        ) from error
    except links.NarrowingWouldWidenError as error:
        raise DemoLoadError(
            f"{target}: the linking module refused to narrow it, because the owner's role, read again "
            f"for the link, would let a role read it that cannot read it now. The owner's row is locked "
            f"during a load, so the likely cause is a change to the roles table, such as names "
            f"exchanged between roles, committed while the load ran."
        ) from error
    except links.NarrowingRefusedError as error:
        raise DemoLoadError(f"{target}: the linking module refused to narrow it to the owner's role.") from error


def _change_status(application, planned: PlannedApplication, new_status: str, owner) -> int:
    try:
        event = application.change_status(new_status, changed_by=owner)
    except ValidationError as refusal:
        if getattr(refusal, "code", None) != JOB_AD_REQUIRED_CODE:
            raise
        raise DemoLoadError(
            f"{planned.key}: cannot be marked {new_status}, because its job ad {planned.job_ad} has no "
            f"extracted text (CR-02)."
        ) from refusal
    return 0 if event is None else 1


def _write(plan: DemoSetPlan, owner, scope, *, allow_unindexed: bool, stored: list) -> DemoLoadReport:
    report = DemoLoadReport(owner_email=owner.email, prep_cards_not_loaded=plan.prep_cards,
                            match_scores_not_loaded=plan.match_scores)
    documents = {}  # path -> Document, so a file several applications name is ingested once
    for planned in plan.applications:
        application = Application.objects.create(owner=owner, status=APPLICATION_DRAFT, **planned.fields)
        report.applications += 1
        report.status_events += 1  # the first event, which create() writes
        for contact in planned.contacts:
            row = Contact.objects.create(application=application, name=contact.name,
                                         organisation=contact.organisation, role=contact.role,
                                         email=contact.email)
            report.contacts += 1
            for number in contact.numbers:
                PhoneNumber.objects.create(contact=row, e164=number.typed, label=number.label)
                report.phone_numbers += 1
        for kind, path in planned.document_links:
            if path not in documents:
                documents[path] = _ingest_document(plan.documents[path], owner, scope,
                                                   allow_unindexed=allow_unindexed, stored=stored, report=report)
            _link(links.link_document, application, documents[path], kind)
            report.document_links[kind] += 1
        for call in planned.calls:
            meeting = _ingest_call(call, scope, allow_unindexed=allow_unindexed, report=report)
            _link(links.link_meeting, application, meeting)
            report.meeting_links += 1
        for new_status in status_path(planned.status, has_job_ad=planned.job_ad is not None):
            report.status_events += _change_status(application, planned, new_status, owner)
    return report


def _remove_stored_files(stored: list) -> None:
    """After a rollback: remove every original the load stored, through its own storage. A file that
    cannot be removed, for whatever reason, is passed over so that the rest are still removed and
    the load's own error is the one raised; the names left are logged."""
    left = []
    for storage, name in stored:
        try:
            storage.delete(name)
        except Exception:  # noqa: BLE001 - one file must not stop the rest, or replace the load's error
            left.append(name)
    if left:
        logger.warning("A demo load rolled back, and these stored files could not be removed: %s", left)


def load_demo_data(*, owner_email: str, data_dir=None, allow_unindexed: bool = False,
                   today: date | None = None) -> DemoLoadReport:
    """Load the demo set in ``data_dir`` (default ``demo-data/``; the command passes no other) into
    the account ``owner_email``, in one transaction, and return what was written. ``today`` is the
    date the relative dates are counted from, the server's local date unless a test gives one.

    Refused before anything is written: an address that names no account, or a retired one; an
    account that has been used; a data folder with no manifest; every problem ``read_demo_set``
    finds; and, unless ``allow_unindexed``, a provider whose ``health()`` says it is unreachable.
    Then, under the owner's row lock: the account checked again, as active and unused; the owner's
    role read, and refused if it does not hold ``contribute_content``, which the upload route
    requires; and the set written with that role's visibility. A failure rolls every row back and
    removes every stored file it can (the module docstring)."""
    owner = _active_owner(owner_email)
    _refuse_a_used_account(owner, permission_scope(owner))
    directory = resolve_data_directory(data_dir)
    # The visibility the routes' serializers check here is a role's name; the one written is read
    # again under the lock below.
    plan = read_demo_set(directory, today=timezone.localdate() if today is None else today,
                         visible_to_roles=[permission_scope(owner)])
    if not allow_unindexed:
        reason = provider_unreachable()
        if reason is not None:
            raise DemoLoadError(
                f"The AI provider (AI_PROVIDER) is not reachable: {reason}. Indexing needs it: check it "
                f"and load again, or pass --allow-unindexed to load the set with each item's status "
                f"reported."
            )

    stored: list = []
    try:
        with transaction.atomic():
            locked = (
                get_user_model().objects.select_for_update(no_key=True, of=("self",))
                .filter(pk=owner.pk).first()
            )
            if locked is None or not _is_active(locked):
                raise DemoLoadError(f"The account {owner.email} was removed or retired during the load.")
            scope = [permission_scope(locked)]
            _refuse_a_used_account(locked, scope[0])
            if not role_holds(locked.role_id, CONTRIBUTE_CONTENT_PERMISSION):
                raise DemoLoadError(
                    f"The role of {owner.email} does not hold {CONTRIBUTE_CONTENT_PERMISSION}, which "
                    f"adding a document needs."
                )
            report = _write(plan, locked, scope, allow_unindexed=allow_unindexed, stored=stored)
    except BaseException:
        _remove_stored_files(stored)
        raise
    return report
