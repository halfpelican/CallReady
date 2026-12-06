"""``apps/applications/links.py`` (C-15, S2-3b): linking narrows the target to the owner's role.

The routes are apps/api/tests/test_c15_owner_only.py's. Here: the read rule held to the platform's
own scoping; the roles a narrowing takes access from, and those it would give access to; the
narrowing written through the model with every chunk re-stamped (summary passages included), and
the chunks re-stamped when the source is narrowed already; the guard that refuses a widening; the
narrowing rolled back with a link that fails; and the scan that keeps role names out of CallReady's
code. Role names appear in these tests, which build the states; the modules scanned use none as a
value.
"""

import ast
import datetime
from pathlib import Path

import pytest
from django.conf import settings

from apps.applications import links
from apps.applications.models import ApplicationDocument, ApplicationMeeting
from apps.applications.tests.builders import make_application, make_document, make_meeting
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICANT_ROLE_NAME,
    APPLICATION_DOCUMENT_RESUME,
    ROLE_NAMES,
    SOURCE_TYPES,
)
from apps.documents.models import ContentChunk, Document
from apps.meetings.models import Meeting, MeetingSummary
from apps.retrieval.scoping import scoped_documents

pytestmark = pytest.mark.django_db

DOCUMENT_SOURCE_TYPE, MEETING_SOURCE_TYPE = SOURCE_TYPES
BOTH = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]


def chunk(source_type, source, index=0, *, ai_generated=False):
    """A chunk stamped from its source, as ingestion stamps it (D-17)."""
    return ContentChunk.objects.create(
        source_type=source_type, source_id=source.pk, chunk_index=index,
        chunk_text=f"SYNTHETIC PASSAGE {index}.", embedding=[0.0] * settings.EMBEDDING_DIMENSION,
        embedding_model="stub-embed", embedding_dimension=settings.EMBEDDING_DIMENSION,
        visible_to_roles=list(source.visible_to_roles), ai_generated=ai_generated,
    )


def stamps(source):
    return sorted(tuple(roles) for roles in ContentChunk.objects.filter(source_id=source.pk)
                  .values_list("visible_to_roles", flat=True))


# --- The read rule is the platform's ---------------------------------------------------------------


@pytest.mark.parametrize(
    "visible_to_roles",
    [[], [APPLICANT_ROLE_NAME], [ADMINISTRATOR_ROLE_NAME], BOTH, ["Nobody we know"],
     [APPLICANT_ROLE_NAME, "Nobody we know"]],
    ids=["empty", "employee", "administrator", "both", "unknown role", "employee and unknown"],
)
@pytest.mark.parametrize("role_name", [*ROLE_NAMES, "Nobody we know"])
def test_reads_answers_as_scoped_documents_does(employee, role_name, visible_to_roles):
    """``reads`` restates the platform's overlap rule for a list in memory; it must agree with the
    database's answer through ``scoped_documents`` for every role and list."""
    document = make_document(employee, visible_to_roles=visible_to_roles)
    in_scope = scoped_documents(role_name=role_name).filter(pk=document.pk).exists()
    assert links.reads(role_name, visible_to_roles) is in_scope


@pytest.mark.parametrize(
    "current, narrowed, losing",
    [
        (BOTH, [ADMINISTRATOR_ROLE_NAME], [APPLICANT_ROLE_NAME]),
        ([APPLICANT_ROLE_NAME], [ADMINISTRATOR_ROLE_NAME], [APPLICANT_ROLE_NAME]),
        (BOTH, [APPLICANT_ROLE_NAME], []),
        ([APPLICANT_ROLE_NAME], [APPLICANT_ROLE_NAME], []),
        ([ADMINISTRATOR_ROLE_NAME], [ADMINISTRATOR_ROLE_NAME], []),
        ([APPLICANT_ROLE_NAME, "Nobody we know"], [APPLICANT_ROLE_NAME], []),
    ],
    ids=["both to administrator", "employee to administrator", "both to employee",
         "employee unchanged", "administrator unchanged", "an unknown name dropped"],
)
def test_the_roles_a_narrowing_takes_access_from(current, narrowed, losing):
    """Every role in the roles table, judged by the platform's effective roles (D-66): narrowing a
    document visible to both roles to the Applicant role takes access from nobody, since
    Administrators read Applicant material."""
    assert links.roles_losing_read_access(current, narrowed) == losing


@pytest.mark.parametrize(
    "current, narrowed, gaining",
    [
        ([ADMINISTRATOR_ROLE_NAME], [APPLICANT_ROLE_NAME], [APPLICANT_ROLE_NAME]),
        ([], [APPLICANT_ROLE_NAME], sorted(ROLE_NAMES)),
        (["Nobody we know"], [ADMINISTRATOR_ROLE_NAME], [ADMINISTRATOR_ROLE_NAME]),
        (BOTH, [ADMINISTRATOR_ROLE_NAME], []),
        (BOTH, [APPLICANT_ROLE_NAME], []),
        ([APPLICANT_ROLE_NAME], [APPLICANT_ROLE_NAME], []),
    ],
    ids=["administrator to employee widens", "nobody's to employee widens", "an unknown name to administrator",
         "both to administrator", "both to employee", "unchanged"],
)
def test_the_roles_a_narrowing_would_give_access_to(current, narrowed, gaining):
    """The widening a link must never write: a role that would read the new list and does not read
    the stored one."""
    assert links.roles_gaining_read_access(current, narrowed) == gaining


# --- The narrowing, written through the model -------------------------------------------------------


def test_an_administrator_owners_link_narrows_the_document_and_every_chunk(administrator, employee):
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    for index in range(3):
        chunk(DOCUMENT_SOURCE_TYPE, document, index)

    link = links.link_document(application, document, APPLICATION_DOCUMENT_RESUME)

    assert link.pk is not None
    assert Document.objects.get(pk=document.pk).visible_to_roles == [ADMINISTRATOR_ROLE_NAME]
    assert stamps(document) == [(ADMINISTRATOR_ROLE_NAME,)] * 3
    assert not scoped_documents(role_name=APPLICANT_ROLE_NAME).filter(pk=document.pk).exists()


def test_a_meetings_summary_passages_are_restamped_with_its_transcript(administrator):
    """``ai_generated`` chunks share the meeting's source id, so the cascade takes them too."""
    application = make_application(administrator)
    meeting = make_meeting(visible_to_roles=BOTH)
    MeetingSummary.objects.create(meeting=meeting, status="Ready", summary_text="SYNTHETIC SUMMARY.")
    chunk(MEETING_SOURCE_TYPE, meeting, 0)
    chunk(MEETING_SOURCE_TYPE, meeting, 1, ai_generated=True)

    links.link_meeting(application, meeting)

    assert Meeting.objects.get(pk=meeting.pk).visible_to_roles == [ADMINISTRATOR_ROLE_NAME]
    assert stamps(meeting) == [(ADMINISTRATOR_ROLE_NAME,)] * 2


def test_an_employee_owners_link_narrows_to_the_employee_role_and_administrators_still_read_it(employee):
    application = make_application(employee)
    document = make_document(employee, visible_to_roles=BOTH)
    chunk(DOCUMENT_SOURCE_TYPE, document)

    links.link_document(application, document, APPLICATION_DOCUMENT_RESUME)

    assert Document.objects.get(pk=document.pk).visible_to_roles == [APPLICANT_ROLE_NAME]
    assert stamps(document) == [(APPLICANT_ROLE_NAME,)]
    assert scoped_documents(role_name=ADMINISTRATOR_ROLE_NAME).filter(pk=document.pk).exists()


def test_a_target_already_visible_to_exactly_the_owners_role_is_not_saved(employee):
    application = make_application(employee)
    document = make_document(employee, visible_to_roles=[APPLICANT_ROLE_NAME])
    assert links.narrow_to_owner(application, document) is False
    assert links.narrow_to_owner(make_application(employee), make_document(employee, visible_to_roles=BOTH)) is True


def test_an_already_narrowed_targets_wider_chunks_are_restamped(administrator, employee):
    """S1: a source already at the owner's role is not saved, so the cascade would not run; its
    chunks are re-stamped all the same, so that a chunk left wider by a write that goes around the
    cascade (visibility.py, D-144: here a direct write to the chunk) is narrowed by the link, and
    ``/api/ask``, which reads the chunk stamp, stops admitting it."""
    document = make_document(employee, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    wide = chunk(DOCUMENT_SOURCE_TYPE, document)
    ContentChunk.objects.filter(pk=wide.pk).update(visible_to_roles=BOTH)  # goes around the cascade

    assert links.link_document(make_application(administrator), document, APPLICATION_DOCUMENT_RESUME)

    assert Document.objects.get(pk=document.pk).visible_to_roles == [ADMINISTRATOR_ROLE_NAME]
    assert stamps(document) == [(ADMINISTRATOR_ROLE_NAME,)]


# --- A link never widens (the guard) -------------------------------------------------------------------


def snapshot_of(source):
    model = type(source)
    return (list(model.objects.get(pk=source.pk).visible_to_roles), stamps(source),
            ApplicationDocument.objects.count(), ApplicationMeeting.objects.count())


def test_an_employee_owners_link_of_an_administrator_only_document_is_refused(employee):
    """A loader's mismatched call, with no race: narrowing an Administrator-only document to the
    Applicant role would let every Applicant read it. Refused under the row lock, and nothing is
    written: not the visibility, not a chunk, not a link."""
    document = make_document(employee, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    chunk(DOCUMENT_SOURCE_TYPE, document)
    before = snapshot_of(document)

    with pytest.raises(links.NarrowingWouldWidenError):
        links.link_document(make_application(employee), document, APPLICATION_DOCUMENT_RESUME)

    assert snapshot_of(document) == before


def test_an_employee_owners_link_of_an_administrator_only_meeting_is_refused(employee):
    meeting = make_meeting(visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    chunk(MEETING_SOURCE_TYPE, meeting)
    chunk(MEETING_SOURCE_TYPE, meeting, 1, ai_generated=True)
    before = snapshot_of(meeting)

    with pytest.raises(links.NarrowingWouldWidenError):
        links.link_meeting(make_application(employee), meeting)

    assert snapshot_of(meeting) == before


def test_a_narrowed_list_passed_in_is_held_to_the_same_guard(administrator, employee):
    """The routes pass their single role read as ``owner_scope_just_read``; a list that would widen
    is refused whoever passed it."""
    document = make_document(employee, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    before = snapshot_of(document)
    with pytest.raises(links.NarrowingWouldWidenError):
        links.link_document(make_application(administrator), document, APPLICATION_DOCUMENT_RESUME,
                            owner_scope_just_read=[APPLICANT_ROLE_NAME])
    assert snapshot_of(document) == before


def test_a_narrowed_list_of_more_than_one_role_is_refused(administrator, employee):
    document = make_document(employee, visible_to_roles=BOTH)
    with pytest.raises(links.OwnerCannotReadError):
        links.link_document(make_application(administrator), document, APPLICATION_DOCUMENT_RESUME,
                            owner_scope_just_read=BOTH)
    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH


@pytest.mark.parametrize("call", ["narrow_to_owner", "link_document", "link_meeting"])
def test_the_owners_scope_cannot_be_passed_by_position(administrator, employee, call):
    """S2-6's first step (C-15's row for S2-6): the list a caller passes is the owner's role as the
    caller has just read it, and it is keyword-only, so a list given by position, meant for
    something else, is a ``TypeError`` and writes nothing. The list here is one the guard would
    accept, so only the position refuses it."""
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    meeting = make_meeting(visible_to_roles=BOTH)
    positional = {
        "narrow_to_owner": lambda: links.narrow_to_owner(application, document, [ADMINISTRATOR_ROLE_NAME]),
        "link_document": lambda: links.link_document(application, document, APPLICATION_DOCUMENT_RESUME,
                                                     [ADMINISTRATOR_ROLE_NAME]),
        "link_meeting": lambda: links.link_meeting(application, meeting, [ADMINISTRATOR_ROLE_NAME]),
    }
    with pytest.raises(TypeError):
        positional[call]()
    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH
    assert Meeting.objects.get(pk=meeting.pk).visible_to_roles == BOTH
    assert not ApplicationDocument.objects.exists() and not ApplicationMeeting.objects.exists()


@pytest.mark.parametrize("call", ["narrow_to_owner", "link_document", "link_meeting"])
def test_the_owners_scope_given_by_name_is_used(administrator, employee, call):
    """The mirror: the same list, named, narrows as the routes' does."""
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    meeting = make_meeting(visible_to_roles=BOTH)
    named = {
        "narrow_to_owner": lambda: links.narrow_to_owner(application, document,
                                                         owner_scope_just_read=[ADMINISTRATOR_ROLE_NAME]),
        "link_document": lambda: links.link_document(application, document, APPLICATION_DOCUMENT_RESUME,
                                                     owner_scope_just_read=[ADMINISTRATOR_ROLE_NAME]),
        "link_meeting": lambda: links.link_meeting(application, meeting,
                                                   owner_scope_just_read=[ADMINISTRATOR_ROLE_NAME]),
    }
    named[call]()
    source = Meeting.objects.get(pk=meeting.pk) if call == "link_meeting" else Document.objects.get(pk=document.pk)
    assert source.visible_to_roles == [ADMINISTRATOR_ROLE_NAME]


def test_the_comparison_is_with_the_stored_list_not_the_instances(administrator, employee):
    """A stale instance that says the document is narrowed already does not stop the narrowing:
    the row is locked and read again."""
    document = make_document(employee, visible_to_roles=BOTH)
    stale = Document.objects.get(pk=document.pk)
    stale.visible_to_roles = [ADMINISTRATOR_ROLE_NAME]  # in memory only
    assert links.narrow_to_owner(make_application(administrator), stale) is True
    assert Document.objects.get(pk=document.pk).visible_to_roles == [ADMINISTRATOR_ROLE_NAME]


def test_the_role_is_reread_from_the_owners_row(employee, administrator_role):
    application = make_application(employee)
    employee.role = administrator_role
    employee.save(update_fields=["role"])
    assert links.owner_scope(application) == [ADMINISTRATOR_ROLE_NAME]


def test_a_link_that_cannot_be_written_takes_the_narrowing_with_it(administrator, employee, monkeypatch):
    """One transaction: the link insert fails after the narrowing, and the document and its chunks
    are as they were."""
    application = make_application(administrator)
    document = make_document(employee, visible_to_roles=BOTH)
    chunk(DOCUMENT_SOURCE_TYPE, document)

    def refuse(**kwargs):
        raise RuntimeError("the link could not be written")

    monkeypatch.setattr(ApplicationDocument.objects, "create", refuse)
    with pytest.raises(RuntimeError):
        links.link_document(application, document, APPLICATION_DOCUMENT_RESUME)

    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH
    assert stamps(document) == [tuple(BOTH)]
    assert not ApplicationDocument.objects.exists()


def test_a_meeting_link_that_cannot_be_written_takes_the_narrowing_with_it(administrator, monkeypatch):
    application = make_application(administrator)
    meeting = make_meeting(visible_to_roles=BOTH, meeting_date=datetime.date(2026, 11, 26))
    chunk(MEETING_SOURCE_TYPE, meeting)

    def refuse(**kwargs):
        raise RuntimeError("the link could not be written")

    monkeypatch.setattr(ApplicationMeeting.objects, "create", refuse)
    with pytest.raises(RuntimeError):
        links.link_meeting(application, meeting)

    assert Meeting.objects.get(pk=meeting.pk).visible_to_roles == BOTH
    assert stamps(meeting) == [tuple(BOTH)]


def test_a_mapping_in_which_the_owner_would_not_read_its_own_role_writes_nothing(administrator, employee, monkeypatch):
    """Fails closed rather than narrowing a document out of its owner's reach. No shipped mapping
    does this; the test replaces the mapping to reach the guard."""
    document = make_document(employee, visible_to_roles=BOTH)
    monkeypatch.setattr(links, "effective_roles", lambda role_name: ())
    with pytest.raises(links.OwnerCannotReadError):
        links.link_document(make_application(administrator), document, APPLICATION_DOCUMENT_RESUME)
    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH
    assert not ApplicationDocument.objects.exists()


# --- C-15: "New CallReady code checks permissions, never role names" ---------------------------------

APPS = Path(__file__).resolve().parents[2]
APPLICATIONS_PACKAGE = APPS / "applications"
API_PACKAGE = APPS / "api"
# CallReady's modules in the platform's apps/api are named application*.py, by convention; the
# guard below fails when a module there imports CallReady's app without following it.
CALLREADY_API_CONVENTION = "application*.py"
# Names that would let code branch on a role: a role-name constant, the list of them, the
# effective-roles mapping itself, and the platform's "reads everything" test. ``effective_roles`` (the
# function) is not among them: the brief asks for the platform's mapping to be read through it.
FORBIDDEN_NAMES = ("EFFECTIVE_ROLES", "reads_everything")


def _production_modules(package, pattern="*.py", recursive=False):
    found = package.rglob(pattern) if recursive else package.glob(pattern)
    return sorted(path for path in found
                  if not {"tests", "migrations"} & set(path.relative_to(package).parts[:-1]))


CALLREADY_PRODUCTION_MODULES = [
    *_production_modules(APPLICATIONS_PACKAGE, recursive=True),
    *_production_modules(API_PACKAGE, CALLREADY_API_CONVENTION),
]


def _forbidden(name: str) -> bool:
    return name.endswith(("ROLE_NAME", "ROLE_NAMES")) or name in FORBIDDEN_NAMES


def role_name_uses(path) -> set:
    """Every role name used as a value in ``path``: a string equal to a role's name, and an import,
    a name or an attribute that is a role-name constant, the role list, ``EFFECTIVE_ROLES`` or
    ``reads_everything``."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    uses = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in ROLE_NAMES:
            uses.add(repr(node.value))
        elif isinstance(node, ast.ImportFrom):
            uses.update(alias.name for alias in node.names if _forbidden(alias.name))
        elif isinstance(node, ast.Name) and _forbidden(node.id):
            uses.add(node.id)
        elif isinstance(node, ast.Attribute) and _forbidden(node.attr):
            uses.add(node.attr)
    return uses


@pytest.mark.parametrize("path", CALLREADY_PRODUCTION_MODULES, ids=lambda path: str(path.relative_to(APPS)))
def test_callready_code_uses_no_role_name_as_a_value(path):
    """C-15: "New CallReady code checks permissions, never role names." Passing the caller's role to
    the platform's scoping functions, storing it, and judging it with ``effective_roles`` is the
    platform's mechanism and needs none of these. Covers every production module of
    ``apps/applications``, its management commands to come included, and CallReady's modules in
    ``apps/api``."""
    assert role_name_uses(path) == set(), path


def test_the_scan_covers_the_modules_it_should():
    names = {str(path.relative_to(APPS)).replace("\\", "/") for path in CALLREADY_PRODUCTION_MODULES}
    assert {"applications/links.py", "applications/models.py", "api/application_views.py",
            "api/application_serializers.py",
            # CR-06 (S2-4): the device tokens, and their routes, which import CallReady's app and
            # so follow the naming convention (C-15: a token is its owner and nothing more).
            "applications/device_tokens.py", "api/application_devices.py",
            # CR-06 (S2-5): the phone's sync, owner only, its links read through the role's scope.
            "api/application_sync.py",
            # CR-06 (S3-2b): the sync's slots, one per user and one for the whole server.
            "api/application_sync_slot.py",
            # CR-13 (S2-6): the demo loader and its command, which create documents and meetings
            # visible to the owner's role, read from the owner's row, and never name one.
            "applications/demo_data.py", "applications/management/commands/load_demo_data.py"} <= names
    assert not any("/tests/" in name or "/migrations/" in name for name in names)


def test_every_api_module_that_imports_callready_follows_the_naming_convention():
    """So that a CallReady module added to apps/api under another name is not silently unscanned."""
    for path in _production_modules(API_PACKAGE):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_callready = any(
            isinstance(node, ast.ImportFrom) and (node.module or "").startswith("apps.applications")
            for node in ast.walk(tree)
        )
        if imports_callready:
            assert path.match(CALLREADY_API_CONVENTION), (
                f"{path.name} imports CallReady's app but is not named {CALLREADY_API_CONVENTION}"
            )


def test_the_scan_sees_role_names_where_they_are():
    """The negative control, for both halves: the platform's constants module spells both roles as
    strings, and its scoping module uses ROLE_NAMES and EFFECTIVE_ROLES by name."""
    constants_uses = role_name_uses(APPS / "core" / "constants.py")
    assert {repr(name) for name in ROLE_NAMES} <= constants_uses
    assert {"ROLE_NAMES", "EFFECTIVE_ROLES"} <= role_name_uses(APPS / "retrieval" / "scoping.py")


def test_the_builders_link_without_narrowing(employee, administrator):
    """The models do not narrow (the models module docstring): a link set down with ``create()``
    leaves the target as visible as it was. The builders rely on it to build hidden links, under
    names that say so."""
    from apps.applications.tests.builders import link_document_without_narrowing

    document = make_document(employee, visible_to_roles=BOTH)
    link_document_without_narrowing(make_application(administrator), document, APPLICATION_DOCUMENT_RESUME)
    assert Document.objects.get(pk=document.pk).visible_to_roles == BOTH
