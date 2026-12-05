"""CR-02's snapshot on the model (S2-3): the two link tables, their constraints and cascades, the
rule for Applied on every model path, two of the write paths that go around it, and the snapshot
lock's predicate.

Benjamin's rulings for S2-3: (1) the job ad is a linked document of kind ``job_ad`` with stored,
non-blank extracted text; (2) a link of a snapshot kind is removed only in Draft; (3) deleting a
document or meeting removes its links and the application keeps its status; (4) only Applied needs
the ad. The routes are apps/api/tests/test_cr02_*.py's.
"""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.applications.models import (
    JOB_AD_REQUIRED_CODE,
    JOB_AD_REQUIRED_MESSAGE,
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    StatusEvent,
)
from apps.applications.tests.builders import (
    JOB_AD_TEXT,
    link_document_without_narrowing,
    link_job_ad,
    link_meeting_without_narrowing,
    make_application,
    make_document,
    make_meeting,
)
from apps.core import constants
from apps.core.constants import (
    ADMINISTRATOR_ROLE_NAME,
    APPLICATION_APPLIED,
    APPLICATION_CLOSED,
    APPLICATION_CONTACTED,
    APPLICATION_DOCUMENT_COVER_LETTER,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_OTHER,
    APPLICATION_DOCUMENT_RESUME,
    APPLICATION_DRAFT,
    APPLICATION_INTERVIEW,
    APPLICATION_STATUS_VALUES,
    DOCUMENT_EXTRACTION_FAILED,
    MINIMUM_CONTENT_LENGTH,
)
from apps.documents.deletion import delete_document
from apps.documents.models import Document, ExtractedContent
from apps.ingestion.chunking import length_in_tokens
from apps.meetings.deletion import delete_meeting
from apps.meetings.models import Meeting

pytestmark = pytest.mark.django_db


def stored_status(application):
    return Application.objects.values_list("status", flat=True).get(pk=application.pk)


def refused_as_job_ad_required(caught):
    return caught.value.code == JOB_AD_REQUIRED_CODE


# --- The vocabulary and the caps ------------------------------------------------------------------


def test_the_four_kinds_and_the_three_snapshot_kinds_are_pinned():
    assert constants.APPLICATION_DOCUMENT_KINDS == ("job_ad", "resume", "cover_letter", "other")
    assert (
        APPLICATION_DOCUMENT_JOB_AD, APPLICATION_DOCUMENT_RESUME, APPLICATION_DOCUMENT_COVER_LETTER,
        APPLICATION_DOCUMENT_OTHER,
    ) == constants.APPLICATION_DOCUMENT_KINDS
    assert constants.SNAPSHOT_DOCUMENT_KINDS == ("job_ad", "resume", "cover_letter")


def test_the_builders_job_ad_is_long_enough_for_ingestion_to_have_stored_it():
    """Below MINIMUM_CONTENT_LENGTH ingestion marks a document "Insufficient content" and writes no
    ExtractedContent row, so a shorter test ad would be one no upload could produce."""
    assert length_in_tokens(JOB_AD_TEXT) >= MINIMUM_CONTENT_LENGTH


def test_the_caps_are_the_briefs():
    assert constants.MAXIMUM_DOCUMENTS_PER_APPLICATION == 50
    assert constants.MAXIMUM_MEETINGS_PER_APPLICATION == 100


def test_the_kind_column_takes_its_choices_from_the_constants():
    choices = [value for value, _ in ApplicationDocument._meta.get_field("kind").choices]
    assert choices == list(constants.APPLICATION_DOCUMENT_KINDS)


def test_each_link_table_is_keyed_by_a_uuid_in_its_own_column():
    assert ApplicationDocument._meta.pk.column == "application_document_id"
    assert ApplicationMeeting._meta.pk.column == "application_meeting_id"
    assert ApplicationDocument._meta.get_field("document").column == "doc_id"


def test_neither_document_nor_meeting_gains_a_relation_to_applications():
    """related_name="+": nothing reached from a Document or a Meeting leads to an application, so
    no platform serializer or query can pick one up by accident."""
    for model in (Document, Meeting):
        names = {field.name for field in model._meta.get_fields()}
        assert not any("application" in name for name in names), model


# --- The constraints ------------------------------------------------------------------------------


def test_a_document_links_one_application_once_whatever_the_kind(employee):
    application = make_application(employee)
    document = make_document(employee)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    with pytest.raises(IntegrityError), transaction.atomic():
        link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_RESUME)
    assert application.document_links.count() == 1


@pytest.mark.parametrize("kind", constants.SNAPSHOT_DOCUMENT_KINDS)
def test_one_link_of_each_snapshot_kind_per_application(employee, kind):
    application = make_application(employee)
    link_document_without_narrowing(application, make_document(employee, title="Synthetic first"), kind)
    with pytest.raises(IntegrityError), transaction.atomic():
        link_document_without_narrowing(application, make_document(employee, title="Synthetic second"), kind)
    assert application.document_links.filter(kind=kind).count() == 1


def test_any_number_of_other_and_one_of_each_snapshot_kind_together(employee):
    application = make_application(employee)
    for kind in constants.SNAPSHOT_DOCUMENT_KINDS:
        link_document_without_narrowing(application, make_document(employee, title=f"Synthetic {kind}"), kind)
    for number in range(3):
        link_document_without_narrowing(application, make_document(employee, title=f"Synthetic other {number}"),
                      APPLICATION_DOCUMENT_OTHER)
    assert application.document_links.count() == 6


def test_another_application_may_link_the_same_document_with_the_same_kind(employee, administrator):
    document = make_document(employee)
    link_document_without_narrowing(make_application(employee), document, APPLICATION_DOCUMENT_JOB_AD)
    link_document_without_narrowing(make_application(administrator), document, APPLICATION_DOCUMENT_JOB_AD)
    assert ApplicationDocument.objects.filter(document=document).count() == 2


def test_a_meeting_may_link_several_applications_but_one_application_once(employee, administrator):
    """No uniqueness across applications: it would refuse the second owner's link and so tell
    them of the first's."""
    meeting = make_meeting()
    first = make_application(employee)
    link_meeting_without_narrowing(first, meeting)
    link_meeting_without_narrowing(make_application(administrator), meeting)
    with pytest.raises(IntegrityError), transaction.atomic():
        link_meeting_without_narrowing(first, meeting)
    assert ApplicationMeeting.objects.filter(meeting=meeting).count() == 2


# --- The cascades (Benjamin's ruling 3) -------------------------------------------------------------


def applied_with(employee):
    application = make_application(employee)
    ad = link_job_ad(application)
    application.change_status(APPLICATION_APPLIED, changed_by=employee)
    return application, ad.document


def test_the_platforms_document_deletion_removes_its_links_and_the_status_stays(employee):
    application, ad = applied_with(employee)
    other_application = make_application(employee, employer="Sample Freight Co")
    link_document_without_narrowing(other_application, ad, APPLICATION_DOCUMENT_OTHER)
    kept = link_document_without_narrowing(application, make_document(employee, title="Synthetic resume"),
                         APPLICATION_DOCUMENT_RESUME)

    delete_document(ad)

    assert not ApplicationDocument.objects.filter(document_id=ad.pk).exists()
    assert ApplicationDocument.objects.filter(pk=kept.pk).exists()
    assert stored_status(application) == APPLICATION_APPLIED
    assert Application.objects.filter(pk=other_application.pk).exists()


def test_a_plain_document_delete_removes_its_links_too(employee):
    application = make_application(employee)
    document = make_document(employee)
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_OTHER)
    document.delete()
    assert not application.document_links.exists()


def test_the_platforms_meeting_deletion_removes_its_links_and_the_status_stays(employee, administrator):
    application, _ad = applied_with(employee)
    meeting = make_meeting()
    link_meeting_without_narrowing(application, meeting)
    link_meeting_without_narrowing(make_application(administrator), meeting)

    delete_meeting(meeting)

    assert not ApplicationMeeting.objects.filter(meeting_id=meeting.pk).exists()
    assert stored_status(application) == APPLICATION_APPLIED


def test_deleting_an_application_removes_its_links_and_leaves_the_documents_and_meetings(employee):
    application = make_application(employee)
    document = make_document(employee)
    meeting = make_meeting()
    link_document_without_narrowing(application, document, APPLICATION_DOCUMENT_JOB_AD)
    link_meeting_without_narrowing(application, meeting)

    application.delete()

    assert not ApplicationDocument.objects.exists()
    assert not ApplicationMeeting.objects.exists()
    assert Document.objects.filter(pk=document.pk).exists()
    assert Meeting.objects.filter(pk=meeting.pk).exists()


# --- The rule for Applied, on every model path (rulings 1 and 4) ---------------------------------


def test_a_change_to_applied_with_no_job_ad_is_refused_and_writes_nothing(employee):
    application = make_application(employee)
    with pytest.raises(ValidationError) as caught:
        application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert refused_as_job_ad_required(caught)
    assert stored_status(application) == APPLICATION_DRAFT
    assert application.status_events.count() == 1


def test_a_change_to_applied_with_a_job_ad_and_its_text_is_made(employee):
    application = make_application(employee)
    link_job_ad(application)
    event = application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert (event.sequence, event.from_status, event.to_status) == (2, APPLICATION_DRAFT, APPLICATION_APPLIED)
    assert stored_status(application) == APPLICATION_APPLIED


@pytest.mark.parametrize(
    "ad",
    [
        {"text": None, "status": DOCUMENT_EXTRACTION_FAILED},
        {"text": ""},
        {"text": "  \n\t  "},
    ],
    ids=["no stored text", "empty text", "whitespace only"],
)
def test_a_job_ad_without_text_does_not_count(employee, ad):
    application = make_application(employee)
    link_job_ad(application, **ad)
    assert application.has_job_ad_text() is False
    with pytest.raises(ValidationError) as caught:
        application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert refused_as_job_ad_required(caught)
    assert stored_status(application) == APPLICATION_DRAFT


@pytest.mark.parametrize("kind", [APPLICATION_DOCUMENT_RESUME, APPLICATION_DOCUMENT_COVER_LETTER,
                                  APPLICATION_DOCUMENT_OTHER])
def test_a_document_with_text_linked_as_another_kind_is_not_the_job_ad(employee, kind):
    application = make_application(employee)
    link_document_without_narrowing(application, make_document(employee), kind)
    assert application.has_job_ad_text() is False


def test_the_newest_extracted_text_is_the_one_read(employee):
    """The detail view's and FR-10's reading: the newest row. A blank newest row means no text,
    whatever an older one held."""
    application = make_application(employee)
    document = link_job_ad(application).document
    assert application.has_job_ad_text() is True
    ExtractedContent.objects.create(document=document, extracted_text="   ")
    assert application.has_job_ad_text() is False


def test_a_job_ad_the_owner_cannot_read_does_not_count(employee):
    """Read through scoped_documents for the owner's role: an Administrator-only ad is not an
    Applicant owner's job ad, and the refusal is the same as for no ad at all."""
    application = make_application(employee)
    link_job_ad(application, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    assert application.has_job_ad_text() is False
    with pytest.raises(ValidationError) as caught:
        application.change_status(APPLICATION_APPLIED, changed_by=employee)
    assert refused_as_job_ad_required(caught)
    # One message whatever the reason, so the refusal does not say the ad exists.
    assert caught.value.messages == [JOB_AD_REQUIRED_MESSAGE]


def test_an_administrator_owner_reads_an_administrator_only_ad(administrator):
    application = make_application(administrator)
    link_job_ad(application, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    assert application.change_status(APPLICATION_APPLIED, changed_by=administrator) is not None


def test_the_owners_scope_decides_not_the_changers(employee, administrator):
    """The owner is the reader (Application.has_job_ad_text): a changed_by with a wider scope does
    not make an ad the owner cannot read count."""
    application = make_application(employee)
    link_job_ad(application, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    with pytest.raises(ValidationError):
        application.change_status(APPLICATION_APPLIED, changed_by=administrator)


def test_a_role_change_is_read_on_the_next_check(employee, administrator_role):
    application = make_application(employee)
    link_job_ad(application, visible_to_roles=[ADMINISTRATOR_ROLE_NAME])
    assert application.has_job_ad_text() is False
    employee.role = administrator_role
    employee.save(update_fields=["role"])
    assert application.has_job_ad_text() is True


def test_applied_already_stored_is_never_refused_and_writes_nothing(employee):
    """A "change" to the status already stored writes nothing, so the rule is not asked: here the
    application reached Applied by a bypass and has no ad at all."""
    application = make_application(employee)
    Application.objects.filter(pk=application.pk).update(status=APPLICATION_APPLIED)
    assert application.change_status(APPLICATION_APPLIED, changed_by=employee) is None
    assert application.status_events.count() == 1


@pytest.mark.parametrize("status", [s for s in APPLICATION_STATUS_VALUES if s not in (APPLICATION_APPLIED, APPLICATION_DRAFT)])
def test_every_other_status_is_reached_without_a_job_ad(employee, status):
    """Ruling 4: only Applied needs the ad."""
    application = make_application(employee)
    assert application.change_status(status, changed_by=employee).to_status == status


def test_inserting_an_application_as_applied_is_refused_and_writes_nothing(employee):
    with pytest.raises(ValidationError) as caught:
        make_application(employee, status=APPLICATION_APPLIED)
    assert refused_as_job_ad_required(caught)
    assert not Application.objects.exists()
    assert not StatusEvent.objects.exists()


@pytest.mark.parametrize("status", [APPLICATION_DRAFT, APPLICATION_CONTACTED, APPLICATION_INTERVIEW, APPLICATION_CLOSED])
def test_inserting_with_another_status_needs_no_job_ad(employee, status):
    assert make_application(employee, status=status).status == status


def test_an_ad_deleted_after_applied_leaves_the_status(employee):
    """Ruling 3: the rule holds when the status is written, not afterwards."""
    application, ad = applied_with(employee)
    delete_document(ad)
    assert stored_status(application) == APPLICATION_APPLIED
    assert application.has_job_ad_text() is False


# --- Write paths that go around the rule, named in the models module docstring -------------------


def test_save_of_an_edited_status_to_applied_goes_around_the_job_ad_rule(employee):
    application = make_application(employee)
    application.status = APPLICATION_APPLIED
    application.save()
    assert stored_status(application) == APPLICATION_APPLIED
    assert not application.document_links.exists()


def test_queryset_update_to_applied_goes_around_the_job_ad_rule(employee):
    application = make_application(employee)
    Application.objects.filter(pk=application.pk).update(status=APPLICATION_APPLIED)
    assert stored_status(application) == APPLICATION_APPLIED
    assert application.has_job_ad_text() is False


# --- The snapshot lock's predicate (ruling 2) -------------------------------------------------------


@pytest.mark.parametrize("kind", constants.APPLICATION_DOCUMENT_KINDS)
@pytest.mark.parametrize("status", APPLICATION_STATUS_VALUES)
def test_a_snapshot_link_is_locked_outside_draft_and_other_never(kind, status):
    link = ApplicationDocument(kind=kind)
    expected = kind in constants.SNAPSHOT_DOCUMENT_KINDS and status != APPLICATION_DRAFT
    assert link.locked_at(status) is expected
