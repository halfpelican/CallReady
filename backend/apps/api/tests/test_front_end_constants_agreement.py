"""The client's copies of server constants in ``frontend/src/constants.js`` must equal
``apps/core/constants.py`` (D-61's gap 13; item 10's finding S4).

``CLAUDE.md`` section 5 puts the tuned constants in ``apps/core/constants.py`` "and nowhere
else", and the front end restates some of them anyway, for a reason each copy's comment
gives: the upload screen refuses a format or a size before a byte is sent (FR-08), the
search field refuses a term under two characters client-side as FR-12 asks, and the question
field keeps Ask disabled until the question is within its bounds. Each is a convenience; the
server decides regardless (invariant 4).

**A drifted copy fails quietly, and in the user's face.** A client minimum above the
server's refuses a search the server would run; a client ceiling below the server's refuses
a file the server would take; a format list that gained an entry sends a file the server will
always answer 415. Nothing in either suite would notice: the front-end suite cannot import
Python, and its fixtures are written against the client's own values.

This test is the tie, built as ``test_in_flight_codes_agreement.py`` and
``apps/accounts/tests/test_password_policy_agreement.py`` are. It reads ``constants.js`` as
text and runs no JavaScript, so it passes on a machine with nothing but Python.

**What it holds**, enumerated from ``constants.js`` on 2 November 2026, every export that
copies a value of ``apps/core/constants.py``:

- ``SEARCH_MINIMUM_LENGTH``, ``SEARCH_MAXIMUM_LENGTH`` (since 10 November 2026),
  ``QUESTION_MINIMUM_LENGTH``, ``QUESTION_MAXIMUM_LENGTH`` and
  ``MAX_UPLOAD_BYTES``: each equal to its server constant.
- ``TAG_NAME_MAXIMUM_LENGTH`` (since 10 November 2026, FR-10's new Topic name): equal to
  ``NAME_MAX_LENGTH``, which is a column width in ``apps/core/models.py`` and not a value of
  ``apps/core/constants.py``, so it is read from there.
- ``MAX_UPLOAD_LABEL``: the ceiling in whole megabytes, as the server's value states it.
- ``MAXIMUM_RECORDING_BYTES``, ``MAXIMUM_RECORDING_LABEL`` and ``TRANSCRIPTION_SAMPLE_RATE``
  (since 10 November 2026, D-123): the largest recording the page decodes, which only the
  client enforces because the recording never reaches the server, its label in whole megabytes,
  and the rate the page resamples to before cutting.
- **FR-03's lockout policy: the absence of a copy** (since 14 November 2026, D-130 decision 7).
  The threshold and the duration are the server's .env values, and the sign-in page fetches them
  from ``GET /api/auth/lockout-policy``. A copy in ``constants.js`` would be the stale value the
  decision removed, so the test fails if one comes back. From 13 November until then, this file
  held the copies equal instead.
- ``ACCEPTED_EXTENSIONS`` and ``ACCEPTED_FORMATS_LABEL``: D-15's four, no more, no fewer.
- ``DOCUMENT_STATUS``, ``ROLES`` and ``SOURCE_TYPE``: the server's whole vocabulary, each
  value once. Equality and not inclusion, for ``DOCUMENT_STATUS`` especially: D-51 is the
  record of a status the server added and the client did not list, which the screens then
  displayed while applying the wrong rule to it.
- ``KNOWLEDGE_MAP_NODE_TYPE``, ``KNOWLEDGE_MAP_RELATIONSHIP`` and
  ``KNOWLEDGE_MAP_TRUNCATION_REASON`` (since 14 November 2026, FR-20, D-132): the node types,
  relationships and truncation reasons ``GET /api/knowledge-map`` returns. The page picks a
  shape, a word and a notice by each, so a value it does not list would be drawn with none. The
  two caps are not copied: they reach the page in the response.
- ``EVIDENCE_MAP_NODE_TYPE`` and ``EVIDENCE_MAP_RELATIONSHIP`` (since 16 November 2026, D-138):
  the node types and the relationship ``GET /api/knowledge-map/evidence`` returns, for the same
  reason.
- ``REMEMBERED_SESSION_DAYS`` (since 17 November 2026, D-137): the days a session started with
  "Remember me" ticked lasts without use. The sign-in page names it in the checkbox's hint, so a
  drifted copy would promise a session the server does not give.
- ``MAX_PICTURE_BYTES``, ``MAX_PICTURE_LABEL``, ``MAX_PICTURE_PIXELS``, ``PICTURE_TYPES`` and
  ``PICTURE_FORMATS_LABEL`` (since 17 November 2026, D-137): the profile picture's limits. The
  Profile page refuses a file over the size, or of a type it does not list, before sending it. It
  does not count pixels, which would mean decoding the picture, and names the pixel ceiling only
  when the server's 413 refuses a picture for it. ``PICTURE_TYPES`` holds the browser's MIME types
  and ``PICTURE_FORMATS`` Pillow's names for the same formats, so Pillow's own table translates one
  into the other.
- ``APPLICATION_NEXT_STEP_MAX_LENGTH`` and ``APPLICATION_NOTES_MAX_LENGTH`` (since 1 December 2026,
  S7-1b, CR-08): the longest next step and notes an application may hold. The Applications page's
  add form refuses a longer one before sending it.
- ``APPLICATION_STATUS_VALUES``, ``LIVE_APPLICATION_STATUSES`` and ``APPLICATION_SOURCE_VALUES``
  (since 1 December 2026, S7-1b, CR-08): the server's whole lists, held equal in order, element for
  element, and not only as sets. The Applications page sorts by status in the list's order, offers
  the statuses as its filter's options and the sources as its add form's, each in its order, and
  filters by the live ones and marks them. A value the client leaves out is one the page cannot
  offer, sort or filter by; one the server does not hold is a filter option that matches nothing,
  a status the page calls live that the phone's caller alert does not count, or a source the server
  refuses with 400.
- ``MAXIMUM_PHONE_NUMBERS_PER_CONTACT`` (since 2 December 2026, S7-1c, CR-08): the most phone numbers
  one contact holds. The application detail page's contact form offers no more number rows than
  this, and at it disables "Add phone number" and says the limit is reached. A copy below the
  server's keeps the user from adding a number the server would take; one above it offers a row
  the server refuses with 400.
- ``DEFAULT_CONTACT_NAME`` (since 2 December 2026, S7-1c, CR-08): the name the server gives a contact
  saved without one. The contact form's name hint tells the user a blank name is saved as it, so a
  drifted copy promises a name the server does not give. Held equal as a string, character for
  character, and read only as a single-quoted string on its line (``_exported_string``).
- ``APPLICATION_DRAFT``, ``APPLICATION_APPLIED`` and ``APPLICATION_DOCUMENT_JOB_AD`` (since 2 December
  2026, S7-1d, CR-02 and CR-08), held as ``DEFAULT_CONTACT_NAME`` is. The server unpacks each from its
  tuple rather than assigning it alone, and ``getattr`` reads it all the same. The application detail
  page decides by them. A job ad, resume or cover letter link offers Remove only while the status
  equals the client's Draft, so a drifted Draft shows every such link locked, in a Draft too, where
  the server would remove it. "Mark as applied" is offered unless the status equals the client's
  Applied, and posts that value, so a drifted Applied offers it on an application already Applied
  and posts a status the server refuses with 400. The page links the job ad with the client's
  ``job_ad``, and finds it among the linked documents by it, so a drifted kind is a link the server
  refuses with 400, and a linked job ad the page lists but does not treat as the job ad: no warning
  that it has no text, and "Mark as applied" asks for a job ad again.
- ``APPLICATION_DOCUMENT_KINDS`` and ``SNAPSHOT_DOCUMENT_KINDS`` (since 2 December 2026, S7-1d, CR-02
  and CR-08), held equal in order, element for element, as the S7-1b lists are. The page lists
  linked documents by kind in the first list's order, which is the server's own sort
  (``apps/api/application_serializers.py``, ``document_link_order``), and offers the kinds in that
  order as the link form's options. A kind in the second list is held once and its link removed
  only in Draft, and the page reads that list to show a link locked or offer Remove. A kind the
  client leaves out is one it cannot offer; one the server does not hold is a link refused with
  400; one the client wrongly calls a snapshot kind shows locked a link the server would remove,
  and the reverse offers a Remove the server refuses with 409 ``snapshot_locked``. The page also
  reads both lists by place: ``utils/applications.js`` ``defaultDocumentKindFor`` takes the first
  snapshot kind not yet linked, and the last kind, ``other``, when all are; and
  ``SNAPSHOT_ALREADY_LINKED_MESSAGES`` gives each snapshot kind its already-linked sentence by its
  place in the second list. So a reorder on the server fails here, and whoever updates the copy
  must check those two reads as well, since this test cannot see them.
- ``DEVICE_USE_RECORD_HOURS`` (since 6 December 2026, S7-1f, CR-06): ``DEVICE_TOKEN_USE_RECORD_INTERVAL``
  in whole hours. The server moves a device token's ``last_used_at`` at most once in that interval,
  and only on a request whose token is live (``apps/applications/device_tokens.py``, ``record_use``),
  so the Devices page's "Last used" column, which shows that time, can be behind by up to it. The
  page's introduction, ``TEXT.devicesIntro``, states the lag from the copy: "up to an hour" while it
  is 1. A drifted copy tells the user the wrong lag for the column they read to judge whether a phone
  is still in use. A copy in whole hours can equal only a whole-hour interval, so the test first
  checks that the server's is one. It also checks that the ``devicesIntro`` line names the copy.
  That does not check what the sentence says; ``frontend/tests/devices.test.jsx`` renders the page
  and reads it.
- ``REGISTRATION_CLOSED_CODE`` (since 8 December 2026, S7-1g, CR-07): the ``code`` on
  ``POST /api/auth/register``'s 403 while registration is closed. The register page tells that 403
  from any other by the code alone, and only then replaces its form with its own closed notice; it
  never reads the reply's ``detail``. A drifted copy reads the closed reply as an ordinary refusal:
  the form stays, and its banner says the user lacks permission, which neither explains nor offers
  the way forward. Held as ``DEFAULT_CONTACT_NAME`` is. ``frontend/tests/registrationSwitch.test.jsx``
  serves the 403 with the server's own code, read from ``apps/core/constants.py``, so the front-end
  suite fails on a drift too. Whether registration is open is not copied: the page reads it from
  ``GET /api/auth/lockout-policy``'s ``registration_open``.

**What it does not hold.** ``TEXT.noAnswerFallback`` and ``TEXT.provenanceRemovedFallback``
are held by the front-end suite, which reads ``apps/core/constants.py`` itself
(``frontend/tests/fakeApi.js``). Two copied texts live in ``constants.js`` whose server
originals are not in ``apps/core/constants.py``: ``TEXT.dashboardRangeInverted`` (the server's
is ``apps/api/serializers.py`` ``DATE_RANGE_REVERSED_MESSAGE``) and the four formats inside
``VALIDATION.fileTypeUnsupported`` (``apps/api/views.py`` ``UNSUPPORTED_FORMAT_MESSAGE``).
Neither is tied here. Nor is the literal "50 MB" in ``apps/api/views.py``
``FILE_TOO_LARGE_MESSAGE``, which is the server restating its own constant and an open item
of its own. Nor are the Applications page's own words for a status:
``TEXT.applicationFormDraftNote`` and ``TEXT.applicationCreated`` name Draft, the server's
``DEFAULT_APPLICATION_STATUS``; ``TEXT.applicationsFilterStatusLive`` names the three live
statuses; ``utils/applications.js`` ``applicationStatusClass``, which both Applications pages use
since S7-1c (it was ``pages/Applications.jsx``'s until then), picks the Offer badge by the literal
``'Offer'``; and the application detail page's ``TEXT.applicationStatusAppliedHint`` and
``TEXT.applicationStatusJobAdRequired`` name Applied, the server's ``APPLICATION_APPLIED``, the
status CR-02's job-ad rule guards. S7-1d adds more of the page's own words for the two:
``TEXT.applicationDocumentLockWarning``, ``TEXT.applicationDocumentLockedNote``,
``TEXT.applicationSnapshotLocked``, ``TEXT.applicationMarkAppliedUnusableAd`` and the three
already-linked sentences (``TEXT.applicationJobAdAlreadyLinked`` and its resume and cover letter
twins) name Draft; ``TEXT.applicationJobAdPickerNoTextWarning``, ``TEXT.applicationJobAdNoTextWarning``,
``TEXT.applicationMarkAppliedHeading``, ``TEXT.applicationMarkAppliedFailedTitle``,
``TEXT.applicationMarkAppliedJobAdUnreadable`` and ``TEXT.applicationMarkAppliedSnapshotHint`` name
Applied. The page's logic reads the tied ``APPLICATION_DRAFT`` and ``APPLICATION_APPLIED``; these
sentences spell the words. ``TEXT.applicationDocumentKinds`` (S7-1d) has the four kinds as its keys,
which ``frontend/tests/applicationSnapshot.test.jsx`` holds equal, in order, to the client's
``APPLICATION_DOCUMENT_KINDS``, and so to the server's through this test; its labels are the page's
own words. Nor are the field lists in ``utils/applications.js``,
``APPLICATION_EDITABLE_FIELDS`` and ``CONTACT_SCALAR_FIELDS``, which restate the writable fields of
``apps/api/application_serializers.py`` ``ApplicationEditSerializer`` and
``ContactWriteSerializer``: they are the contract's field names, not values of
``apps/core/constants.py``. The same goes for the fields S7-1d's link forms read a 400 under,
``document`` and ``kind`` (``utils/applications.js`` ``documentLinkFailure``) and ``meeting``
(``components/ApplicationMeetingsSection.jsx``), which are ``DocumentLinkWriteSerializer``'s and
``MeetingLinkWriteSerializer``'s.

**Nor the document statuses that have stored text** (S7-1d). ``utils/applications.js`` builds
``DOCUMENT_TEXT_STATUSES``, Indexed, Partially indexed and Indexing failed, from the tied
``DOCUMENT_STATUS``. By it the page warns that a linked job ad has no extracted text, offers Mark as
applied's flow only a document that has some, and treats a linked job ad as usable for Applied.
The server holds no constant to equal it. It decides Applied by whether the job ad's newest
``ExtractedContent`` row holds text that is not blank (``apps/applications/models.py``,
``Application.has_job_ad_text``), and ingestion writes that row only for those three statuses;
``docs/api-contract.md`` ("CallReady — CR-02 snapshot", the linked document object) says so in
words alone. A set written into this test would be a copy the test made up, not the server's, so the
set is left untied. Even right, it approximates: a document in one of the three whose text is blank
still fails the rule, and the page then meets the server's 409 ``job_ad_required``, which it
handles. Nor the two caps, ``MAXIMUM_DOCUMENTS_PER_APPLICATION`` and
``MAXIMUM_MEETINGS_PER_APPLICATION``, which the page does not copy: it names no number and knows the
cap only by the 409's code (``test_in_flight_codes_agreement.py``). Nor the pasted job ad's file:
``safeJobAdFilename`` names it ``.txt``, ``buildApplicationUploadPayload`` types it ``text/plain``,
and ``TEXT.applicationJobAdTextHint`` says it is saved as a TXT document. Each assumes TXT is among
D-15's four, which ``ACCEPTED_EXTENSIONS`` ties above. Were TXT dropped there, the page's own
``screenFile`` would refuse the pasted text before sending it. The slug's 60-character cut is the
page's own choice and has no server value to equal.
``LOCKOUT_WARNING_REMAINING`` is the sign-in page's own rule (Benjamin's decision 2,
D-130) and has no server value to equal. The minutes in ``TEXT.accountMayBeLocked`` come from
the fetched policy. ``PICTURE_EXTENSIONS`` has no server value to equal either: the server reads a
picture's format from its content and never from its name, and the page reads the extension only
for a file the browser gave no type. The contract's sentences in ``PROFILE_TEXT`` (the picture's
400, 413s and 415, ``picture_busy``, and the password change's 200) are held to
``docs/api-contract.md`` by ``frontend/tests/profilePicture.test.jsx``, not here.
"""

from __future__ import annotations

import ast
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from PIL import Image

from apps.core import constants
from apps.core import models as core_models

CLIENT_CONSTANTS = Path(settings.BASE_DIR) / "frontend" / "src" / "constants.js"

# The upload ceiling is stated in binary megabytes on both sides: 50 * 1024 * 1024.
MEGABYTE = 1024 * 1024

# (the client's export, the server constant it copies)
BOUNDS = [
    ("SEARCH_MINIMUM_LENGTH", "MINIMUM_SEARCH_LENGTH"),
    ("SEARCH_MAXIMUM_LENGTH", "MAXIMUM_SEARCH_LENGTH"),
    ("QUESTION_MINIMUM_LENGTH", "MINIMUM_QUESTION_LENGTH"),
    ("QUESTION_MAXIMUM_LENGTH", "MAXIMUM_QUESTION_LENGTH"),
    ("MAX_UPLOAD_BYTES", "MAX_UPLOAD_BYTES"),
    ("MAXIMUM_RECORDING_BYTES", "MAXIMUM_RECORDING_BYTES"),
    ("TRANSCRIPTION_SAMPLE_RATE", "TRANSCRIPTION_SAMPLE_RATE"),
    # D-137's profile picture: the Profile page refuses a larger file before sending it.
    ("MAX_PICTURE_BYTES", "MAX_PICTURE_BYTES"),
    # CR-08's Applications page (S7-1b): the add form refuses a longer next step or notes before
    # sending them.
    ("APPLICATION_NEXT_STEP_MAX_LENGTH", "APPLICATION_NEXT_STEP_MAX_LENGTH"),
    ("APPLICATION_NOTES_MAX_LENGTH", "APPLICATION_NOTES_MAX_LENGTH"),
    # CR-08's application detail page (S7-1c): the contact form offers no more number rows than
    # this, and at it disables "Add phone number" and says so.
    ("MAXIMUM_PHONE_NUMBERS_PER_CONTACT", "MAXIMUM_PHONE_NUMBERS_PER_CONTACT"),
]

# (the client's export, the server string it copies), each a single-quoted string on one line, held
# equal character for character. A server name may be unpacked from a tuple rather than assigned
# alone, as APPLICATION_DRAFT is; getattr reads it either way.
STRINGS = [
    # CR-08's application detail page (S7-1c): the contact form's name hint names the name a contact
    # saved without one is given.
    ("DEFAULT_CONTACT_NAME", "DEFAULT_CONTACT_NAME"),
    # CR-02's snapshot on the same page (S7-1d): a job ad, resume or cover letter link offers Remove
    # only in Draft; "Mark as applied" is offered unless the status is Applied, and posts Applied;
    # the job ad is linked with, and found among the links by, its kind.
    ("APPLICATION_DRAFT", "APPLICATION_DRAFT"),
    ("APPLICATION_APPLIED", "APPLICATION_APPLIED"),
    ("APPLICATION_DOCUMENT_JOB_AD", "APPLICATION_DOCUMENT_JOB_AD"),
    # CR-07's register page (S7-1g): it tells the register route's 403 while registration is closed
    # from any other 403 by this code alone, and then shows its own closed notice in place of the form.
    ("REGISTRATION_CLOSED_CODE", "REGISTRATION_CLOSED_CODE"),
]

# (the client's export, the column width in apps/core/models.py it copies). The new Topic
# name's limit is the width of Tags.tag_name and the apply route's max_length (FR-10).
COLUMN_BOUNDS = [
    ("TAG_NAME_MAXIMUM_LENGTH", "NAME_MAX_LENGTH"),
]

VOCABULARIES = [
    ("DOCUMENT_STATUS", "DOCUMENT_STATUS_VALUES"),
    ("ROLES", "ROLE_NAMES"),
    ("SOURCE_TYPE", "SOURCE_TYPES"),
    # FR-20's knowledge map (D-132).
    ("KNOWLEDGE_MAP_NODE_TYPE", "KNOWLEDGE_MAP_NODE_TYPES"),
    ("KNOWLEDGE_MAP_RELATIONSHIP", "KNOWLEDGE_MAP_RELATIONSHIPS"),
    ("KNOWLEDGE_MAP_TRUNCATION_REASON", "KNOWLEDGE_MAP_TRUNCATION_REASONS"),
    # The knowledge map's second view, claims and passages (D-138).
    ("EVIDENCE_MAP_NODE_TYPE", "EVIDENCE_MAP_NODE_TYPES"),
    ("EVIDENCE_MAP_RELATIONSHIP", "EVIDENCE_MAP_RELATIONSHIPS"),
]

# (the client's export, the server tuple it copies), each a one-line array held equal in order,
# element for element. Equal as sets is not enough where the page reads the order.
ORDERED_VOCABULARIES = [
    # CR-08's Applications page (S7-1b): it sorts by status in this order and offers the statuses,
    # in it, as its filter's options.
    ("APPLICATION_STATUS_VALUES", "APPLICATION_STATUS_VALUES"),
    # The page's Live filter and its live badge.
    ("LIVE_APPLICATION_STATUSES", "LIVE_APPLICATION_STATUSES"),
    # The add form's source options, in this order.
    ("APPLICATION_SOURCE_VALUES", "APPLICATION_SOURCE_VALUES"),
    # CR-02's snapshot on the application detail page (S7-1d): it lists linked documents by kind in
    # this order, the server's own sort, and offers the kinds in it; the last is its fallback kind.
    ("APPLICATION_DOCUMENT_KINDS", "APPLICATION_DOCUMENT_KINDS"),
    # The kinds held once, whose link is removed only in Draft. The page locks a link by this list,
    # and picks the link form's default kind and each kind's already-linked sentence by place in it.
    ("SNAPSHOT_DOCUMENT_KINDS", "SNAPSHOT_DOCUMENT_KINDS"),
]

# `key: 'value',` inside an exported object, a single-quoted string on one line.
OBJECT_ENTRY = re.compile(r"^\s+([A-Za-z_][A-Za-z0-9_]*): ('(?:[^'\\]|\\.)*'),?\s*$")
# What else may sit inside such an object without being an entry.
OBJECT_FILLER = re.compile(r"^\s*(//.*)?$")
# A single-quoted string, as _javascript_string reads one.
STRING_LITERAL = r"'(?:[^'\\]|\\.)*'"
# `['value', 'value']`, a whole array on one line: single-quoted strings between commas, and nothing
# else. An empty array matches, so that the test, not the reader, is what refuses one.
ARRAY_OF_STRINGS = re.compile(rf"\[\s*(?:{STRING_LITERAL}(?:\s*,\s*{STRING_LITERAL})*\s*,?\s*)?\]")


@pytest.fixture(scope="module")
def client_source() -> str:
    if not CLIENT_CONSTANTS.exists():
        pytest.fail(
            f"{CLIENT_CONSTANTS} is missing. The screens read their copies of the server's "
            "constants from it; if it moved, point this test at the new file rather than "
            "deleting it."
        )
    return CLIENT_CONSTANTS.read_text(encoding="utf-8")


def _exported(source: str, name: str) -> str:
    """The right-hand side of `export const <name> = ...`, as written on its line."""
    match = re.search(rf"^export const {re.escape(name)} = (.+)$", source, re.MULTILINE)
    assert match, f"{name} is not exported from constants.js; did it move or get renamed?"
    return match.group(1).strip()


def _javascript_string(literal: str) -> str:
    """A single-quoted JS string literal, decoded. JS and Python agree on the escapes such a
    literal can hold, so Python's own parser reads it safely."""
    assert re.fullmatch(r"'(?:[^'\\]|\\.)*'", literal), f"not a single-quoted string: {literal}"
    return ast.literal_eval(literal)


def _javascript_integer(expression: str) -> int:
    """An integer written as digits, or as a product of digits (`50 * 1024 * 1024`). A number may
    hold JavaScript's numeric separator, one underscore between two digits (`25_000_000`), which
    JavaScript ignores and so is dropped here. Nothing else is evaluated."""
    number = r"\d+(?:_\d+)*"
    assert re.fullmatch(rf"{number}(\s*\*\s*{number})*", expression), (
        f"not an integer or a product of them: {expression}"
    )
    product = 1
    for factor in expression.split("*"):
        product *= int(factor.replace("_", ""))
    return product


def _exported_object(source: str, name: str) -> dict[str, str]:
    """`export const <name> = { key: 'value', ... }`, each entry on its own line. A line in the
    object that is neither an entry nor a comment fails here rather than being skipped, so an
    entry written some other way cannot drop out of the comparison unseen."""
    match = re.search(rf"^export const {re.escape(name)} = \{{\n(.*?)^\}}", source, re.MULTILINE | re.DOTALL)
    assert match, f"{name} is not exported from constants.js as an object; did it move or get renamed?"
    entries: dict[str, str] = {}
    for line in match.group(1).splitlines():
        entry = OBJECT_ENTRY.match(line)
        if entry:
            entries[entry.group(1)] = _javascript_string(entry.group(2))
            continue
        assert OBJECT_FILLER.match(line), f"{name} holds a line this test cannot read: {line.strip()!r}"
    return entries


def _exported_array(source: str, name: str) -> list[str]:
    """`export const <name> = ['value', ...]`, the whole array on its own line, in its order. A
    right-hand side that is anything else fails here rather than being read in part: an array over
    several lines, an element that is not a single-quoted string, a spread, a comment after it. So a
    value written some other way cannot drop out of the comparison unseen."""
    literal = _exported(source, name)
    assert ARRAY_OF_STRINGS.fullmatch(literal), (
        f"{name} is not a one-line array of single-quoted strings, which is all this test reads: {literal}"
    )
    return [_javascript_string(element) for element in re.findall(STRING_LITERAL, literal)]


def _exported_string(source: str, name: str) -> str:
    """`export const <name> = 'text'`, a single-quoted string alone on its line, decoded. A right-hand
    side that is anything else fails here rather than being read in part: a template literal, a
    double-quoted string, a string joined from parts or continued onto another line, a semicolon or a
    comment after it. So a value written some other way cannot drop out of the comparison unseen."""
    literal = _exported(source, name)
    assert re.fullmatch(STRING_LITERAL, literal), (
        f"{name} is not a one-line single-quoted string, which is all this test reads: {literal}"
    )
    return _javascript_string(literal)


@pytest.mark.parametrize(("client_name", "server_name"), BOUNDS, ids=[client for client, _ in BOUNDS])
def test_the_clients_copy_of_each_bound_equals_the_server_constant(client_source, client_name, server_name):
    client = _javascript_integer(_exported(client_source, client_name))
    server = getattr(constants, server_name)
    assert client == server, (
        f"constants.js has {client_name} = {client}, and apps/core/constants.py has "
        f"{server_name} = {server}. The screen would refuse, or allow, what the server does not."
    )


@pytest.mark.parametrize(
    ("client_name", "server_name"), COLUMN_BOUNDS, ids=[client for client, _ in COLUMN_BOUNDS]
)
def test_the_clients_copy_of_each_column_width_equals_the_model_constant(client_source, client_name, server_name):
    client = _javascript_integer(_exported(client_source, client_name))
    server = getattr(core_models, server_name)
    assert client == server, (
        f"constants.js has {client_name} = {client}, and apps/core/models.py has "
        f"{server_name} = {server}. The screen would refuse, or allow, what the server does not."
    )


@pytest.mark.parametrize(("client_name", "server_name"), STRINGS, ids=[client for client, _ in STRINGS])
def test_the_clients_copy_of_each_string_equals_the_server_constant(client_source, client_name, server_name):
    client = _exported_string(client_source, client_name)
    server = getattr(constants, server_name)
    assert isinstance(server, str), f"apps/core/constants.py has {server_name} = {server!r}, not a string"
    assert client == server, (
        f"constants.js has {client_name} = {client!r}, and apps/core/constants.py has "
        f"{server_name} = {server!r}. The screen would name, or decide by, a value the server does not use."
    )


def test_the_clients_remembered_session_days_equal_the_servers(client_source):
    """D-137's "Remember me": the hint beside the checkbox names how long the session lasts
    without use, from the client's copy, and the server keeps the session that long."""
    client = _javascript_integer(_exported(client_source, "REMEMBERED_SESSION_DAYS"))
    assert client == constants.REMEMBERED_SESSION_DAYS, (
        f"constants.js has REMEMBERED_SESSION_DAYS = {client}, and apps/core/constants.py has "
        f"{constants.REMEMBERED_SESSION_DAYS}. The sign-in page's hint would promise a session "
        "length the server does not give."
    )


def test_the_clients_device_use_record_hours_equal_the_servers_interval(client_source):
    """CR-06's Devices page (S7-1f): the server moves a device token's last_used_at at most once
    every DEVICE_TOKEN_USE_RECORD_INTERVAL, so the "Last used" column can be behind by up to it, and
    the page's introduction names that lag from the client's copy, in whole hours."""
    interval = constants.DEVICE_TOKEN_USE_RECORD_INTERVAL
    assert interval > timedelta(0) and interval % timedelta(hours=1) == timedelta(0), (
        f"apps/core/constants.py has DEVICE_TOKEN_USE_RECORD_INTERVAL = {interval!r}, not a positive whole "
        "number of hours. constants.js copies it as DEVICE_USE_RECORD_HOURS, and a copy in whole hours can "
        "only equal a whole-hour interval: the copy and the Devices page's sentence need a different unit."
    )
    client = _javascript_integer(_exported(client_source, "DEVICE_USE_RECORD_HOURS"))
    server = interval // timedelta(hours=1)
    assert client == server, (
        f"constants.js has DEVICE_USE_RECORD_HOURS = {client}, and apps/core/constants.py has "
        f"DEVICE_TOKEN_USE_RECORD_INTERVAL = {interval!r}, {server} in whole hours. The Devices page "
        "would tell the user its Last used column can be behind by a span the server does not use."
    )


def test_the_devices_intro_names_the_clients_copy(client_source):
    """TEXT.devicesIntro states the Last used lag from DEVICE_USE_RECORD_HOURS, so the test above
    holds the sentence as well as the copy.

    This finds the entry by its key and reads its one line as text. It proves the name appears on
    that line, and not what the rendered sentence says: an entry that names the copy can still spell
    a lag itself, as it spells "an hour" when the copy is 1. frontend/tests/devices.test.jsx renders
    the page and reads the sentence."""
    lines = re.findall(r"^[ \t]+devicesIntro:(.*)$", client_source, re.MULTILINE)
    assert len(lines) == 1, (
        f"constants.js has {len(lines)} lines that start with the key devicesIntro; this test reads exactly one"
    )
    assert re.search(r"\bDEVICE_USE_RECORD_HOURS\b", lines[0]), (
        "The devicesIntro line of constants.js does not read DEVICE_USE_RECORD_HOURS. If the sentence now "
        "states the lag in a literal of its own, it no longer follows the server's interval: build it from "
        "the copy again. If the entry now runs over several lines, this test reads only the first: teach it "
        "to read the rest rather than dropping the check."
    )


def test_the_client_holds_no_copy_of_the_lockout_policy(client_source):
    """D-130 decision 7: the policy is the server's .env, fetched at run time. A built-in copy
    would warn, lock or count down by a value the server no longer uses after a .env change."""
    for name in ("LOCKOUT_THRESHOLD", "LOCKOUT_DURATION"):
        copies = re.findall(rf"^\s*(?:export\s+)?const\s+({name}\w*)\s*=", client_source, re.MULTILINE)
        assert not copies, (
            f"constants.js declares {copies}, a copy of FR-03's lockout policy. Since D-130 decision 7 "
            "the sign-in page reads it from GET /api/auth/lockout-policy."
        )


def test_the_clients_upload_ceiling_label_states_the_servers_ceiling(client_source):
    assert constants.MAX_UPLOAD_BYTES % MEGABYTE == 0, "the server's ceiling is no longer a whole number of MB"
    label = _javascript_string(_exported(client_source, "MAX_UPLOAD_LABEL"))
    assert label == f"{constants.MAX_UPLOAD_BYTES // MEGABYTE} MB", (
        f"constants.js tells the user the ceiling is {label!r}; the server's is "
        f"{constants.MAX_UPLOAD_BYTES} bytes."
    )


def test_the_clients_recording_ceiling_label_states_the_servers_ceiling(client_source):
    assert constants.MAXIMUM_RECORDING_BYTES % MEGABYTE == 0, "the recording ceiling is no longer whole MB"
    label = _javascript_string(_exported(client_source, "MAXIMUM_RECORDING_LABEL"))
    assert label == f"{constants.MAXIMUM_RECORDING_BYTES // MEGABYTE} MB", (
        f"constants.js tells the user the recording ceiling is {label!r}; the server's constant is "
        f"{constants.MAXIMUM_RECORDING_BYTES} bytes."
    )


def test_the_clients_accepted_extensions_are_the_servers_four(client_source):
    literal = _exported(client_source, "ACCEPTED_EXTENSIONS")
    assert re.fullmatch(r"\[\s*'[^']*'(\s*,\s*'[^']*')*\s*,?\s*\]", literal), f"not a list of strings: {literal}"
    client = ast.literal_eval(literal)
    assert len(client) == len(set(client)), f"ACCEPTED_EXTENSIONS lists an extension twice: {client}"
    assert set(client) == set(constants.ACCEPTED_EXTENSIONS), (
        f"constants.js accepts {sorted(client)} before upload; the server's are "
        f"{sorted(constants.ACCEPTED_EXTENSIONS)} (D-15)."
    )


def test_the_clients_accepted_formats_label_names_the_servers_four(client_source):
    label = _javascript_string(_exported(client_source, "ACCEPTED_FORMATS_LABEL"))
    named = [part.strip() for part in label.split(",")]
    assert all(part and part == part.upper() for part in named), f"not a list of upper-case formats: {label!r}"
    assert len(named) == len(set(named)), f"ACCEPTED_FORMATS_LABEL names a format twice: {label!r}"
    assert {part.lower() for part in named} == set(constants.ACCEPTED_FORMATS), (
        f"The refusal message names {label!r}; the server accepts {sorted(constants.ACCEPTED_FORMATS)} (D-15)."
    )


def test_the_clients_picture_pixel_ceiling_equals_the_servers(client_source):
    """D-137: the Profile page does not count a picture's pixels, which would mean decoding it, so
    it never refuses a picture for them. It names the ceiling when the server's 413 does."""
    client = _javascript_integer(_exported(client_source, "MAX_PICTURE_PIXELS"))
    assert client == constants.MAX_PICTURE_PIXELS, (
        f"constants.js has MAX_PICTURE_PIXELS = {client}, and apps/core/constants.py has "
        f"{constants.MAX_PICTURE_PIXELS}. When the server refuses a picture for its pixels, the "
        "Profile page would name a ceiling the server does not apply."
    )


def test_the_clients_picture_ceiling_label_states_the_servers_ceiling(client_source):
    assert constants.MAX_PICTURE_BYTES % MEGABYTE == 0, "the picture ceiling is no longer a whole number of MB"
    label = _javascript_string(_exported(client_source, "MAX_PICTURE_LABEL"))
    assert label == f"{constants.MAX_PICTURE_BYTES // MEGABYTE} MB", (
        f"constants.js tells the user the picture ceiling is {label!r}; the server's is "
        f"{constants.MAX_PICTURE_BYTES} bytes."
    )


def test_the_clients_picture_types_name_the_servers_picture_formats(client_source):
    """D-137: the Profile page's file picker offers PICTURE_TYPES, and the page sends a file of no
    other type. The server opens a picture only as one of PICTURE_FORMATS, so a type the client
    lists and the server does not is a file the page sends and the server always refuses with the
    415, and a format the client leaves out is a picture the page refuses that the server would
    take. The client names the formats by MIME type and the server by Pillow's names, and Pillow
    decides on the server, so Pillow's own table gives each format's type."""
    literal = _exported(client_source, "PICTURE_TYPES")
    assert re.fullmatch(r"\[\s*'[^']*'(\s*,\s*'[^']*')*\s*,?\s*\]", literal), f"not a list of strings: {literal}"
    client = ast.literal_eval(literal)
    assert len(client) == len(set(client)), f"PICTURE_TYPES lists a type twice: {client}"
    # Image.MIME is empty until the format plugins are loaded, WebP's among them.
    Image.init()
    untyped = [name for name in constants.PICTURE_FORMATS if name not in Image.MIME]
    assert not untyped, (
        f"Pillow gives no MIME type for {untyped}, so this test cannot say what a browser calls them"
    )
    server = sorted(Image.MIME[name] for name in constants.PICTURE_FORMATS)
    assert set(client) == set(server), (
        f"constants.js PICTURE_TYPES is {sorted(client)}; apps/core/constants.py PICTURE_FORMATS is "
        f"{list(constants.PICTURE_FORMATS)}, which Pillow types as {server}. The Profile page would "
        "refuse a picture the server takes, or send one the server always refuses (D-137)."
    )


def test_the_clients_picture_formats_label_names_the_servers_formats(client_source):
    """The Profile page's refusal names the formats it takes, as FR-08's names its four. The label
    writes WebP as its makers do, and Pillow's name is WEBP, so the two are compared upper-cased."""
    label = _javascript_string(_exported(client_source, "PICTURE_FORMATS_LABEL"))
    named = [part.strip().upper() for part in label.split(",")]
    assert all(named), f"not a list of formats: {label!r}"
    assert len(named) == len(set(named)), f"PICTURE_FORMATS_LABEL names a format twice: {label!r}"
    assert set(named) == set(constants.PICTURE_FORMATS), (
        f"The Profile page's refusal names {label!r}; the server reads {list(constants.PICTURE_FORMATS)} (D-137)."
    )


@pytest.mark.parametrize(("client_name", "server_name"), VOCABULARIES, ids=[client for client, _ in VOCABULARIES])
def test_the_clients_copy_of_each_vocabulary_lists_every_server_value_once(client_source, client_name, server_name):
    client = list(_exported_object(client_source, client_name).values())
    server = getattr(constants, server_name)
    # Not vacuous: the object was read and holds at least as many entries as the server has.
    assert len(client) >= len(server), f"{client_name} was read as {client}"
    assert len(client) == len(set(client)), f"{client_name} lists a value twice: {client}"
    assert set(client) == set(server), (
        f"constants.js {client_name} holds {sorted(client)}; apps/core/constants.py "
        f"{server_name} is {sorted(server)}. A value the client does not list is displayed "
        "with no rule of its own (D-51)."
    )


@pytest.mark.parametrize(
    ("client_name", "server_name"), ORDERED_VOCABULARIES, ids=[client for client, _ in ORDERED_VOCABULARIES]
)
def test_the_clients_copy_of_each_ordered_list_equals_the_servers_in_order(client_source, client_name, server_name):
    client = _exported_array(client_source, client_name)
    server = list(getattr(constants, server_name))
    # Not vacuous: the array was read and holds at least one value.
    assert client, f"{client_name} was read as {client}"
    assert client == server, (
        f"constants.js {client_name} is {client}; apps/core/constants.py {server_name} is {server}. "
        "The page would offer, sort, filter or lock by a value the server does not hold, leave out one "
        "it does, or order them other than the server does."
    )
