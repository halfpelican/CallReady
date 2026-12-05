"""Rows for the applications tests (CR-01, S2-1; CR-02, S2-3; and the sync's, CR-06, S2-5).

Every name, employer and address here is invented, and every number is one ACMA reserves for
fiction, from the allow-list in android/app/src/test/java/au/com/callready/testing/
AcmaFictionNumbers.kt: the root CLAUDE.md allows no real personal data anywhere. The job ad, the
resume and the meeting are synthetic too, and say so.
"""

import datetime

from django.utils import timezone

from apps.applications.models import (
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
    PhoneNumber,
)
from apps.core.constants import (
    APPLICANT_ROLE_NAME,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_OTHER,
    DOCUMENT_INDEXED,
)
from apps.documents.models import Document, ExtractedContent
from apps.meetings.models import Meeting

ROLE_TITLE = "Graduate Data Analyst"
EMPLOYER = "Example Logistics Pty Ltd"

# A synthetic job ad's text, obviously invented, and at least MINIMUM_CONTENT_LENGTH (50) words, so
# ingestion would have stored it: below that a document is "Insufficient content" and gets no
# ExtractedContent row. test_snapshot.py pins the length.
JOB_AD_TITLE = "Synthetic job ad: Graduate Data Analyst at Example Logistics"
JOB_AD_TEXT = (
    "SYNTHETIC JOB AD FOR TESTS. Example Logistics Pty Ltd, an invented company, is hiring a "
    "Graduate Data Analyst to build dashboards, clean shipment data and present findings to a "
    "fictional operations team every week. Applicants should know SQL and Python, enjoy explaining "
    "numbers to people who are not analysts, and be comfortable asking questions when the data "
    "looks wrong. The role starts in February, is based in an imaginary office, and includes "
    "mentoring from a senior analyst. Apply with a resume and a short cover letter."
)
# Visible to Applicants, which the Administrator reads too (D-66): both roles read it.
BOTH_ROLES_SCOPE = [APPLICANT_ROLE_NAME]

# Allow-listed fiction numbers, as typed and as stored.
MOBILE_TYPED = "0491 570 156"
MOBILE_E164 = "+61491570156"
LANDLINE_TYPED = "(03) 7010 2481"
LANDLINE_E164 = "+61370102481"


def make_application(owner, **fields) -> Application:
    values = {"role_title": ROLE_TITLE, "employer": EMPLOYER}
    values.update(fields)
    return Application.objects.create(owner=owner, **values)


def make_contact(application, **fields) -> Contact:
    values = {
        "name": "Pat Placeholder",
        "organisation": "Example Talent Partners",
        "role": "Recruiter",
        "email": "pat.placeholder@example.com",
    }
    values.update(fields)
    return Contact.objects.create(application=application, **values)


def make_phone_number(contact, e164=MOBILE_TYPED, **fields) -> PhoneNumber:
    return PhoneNumber.objects.create(contact=contact, e164=e164, **fields)


def make_document(uploader, *, title=JOB_AD_TITLE, text=JOB_AD_TEXT, visible_to_roles=None,
                  **fields) -> Document:
    """A document row and, unless ``text`` is None, one ``ExtractedContent`` row holding ``text``:
    the two things CR-02's rule for Applied reads. The status is Indexed unless given.

    Not a whole ingested document: there is no stored file and there are no chunks, which an
    ingestion that reached Indexed would have written. ``text=None`` with an "Extraction failed"
    status is the row ingestion leaves when it finds no text. A blank ``text`` is a row ingestion
    never writes, which a test passes to reach the rule's "not blank" branch directly."""
    values = {"file_type": "txt", "status": DOCUMENT_INDEXED,
              "visible_to_roles": list(BOTH_ROLES_SCOPE if visible_to_roles is None else visible_to_roles)}
    values.update(fields)
    document = Document.objects.create(title=title, uploaded_by=uploader, **values)
    if text is not None:
        ExtractedContent.objects.create(document=document, extracted_text=text)
    return document


def make_meeting(*, title="Synthetic phone screen with Example Logistics", visible_to_roles=None,
                 meeting_date=datetime.date(2026, 11, 25)) -> Meeting:
    """A meeting row only, written directly: its short transcript is shorter than
    ``POST /api/meetings`` accepts (MINIMUM_CONTENT_LENGTH), and it has no chunks. The links read
    only its id, title, date and ``visible_to_roles``."""
    return Meeting.objects.create(
        title=title, meeting_date=meeting_date,
        transcript_text="SYNTHETIC CALL NOTES FOR TESTS. The recruiter asked about SQL and start dates.",
        visible_to_roles=list(BOTH_ROLES_SCOPE if visible_to_roles is None else visible_to_roles),
    )


def link_document_without_narrowing(application, document, kind) -> ApplicationDocument:
    """A link set down directly, **without** the narrowing a route's link does (C-15,
    ``apps/applications/links.py``): the document keeps its visibility. For setting up a state; a
    test of the narrowing links through the route or ``links.link_document``."""
    return ApplicationDocument.objects.create(application=application, document=document, kind=kind)


def link_meeting_without_narrowing(application, meeting) -> ApplicationMeeting:
    """``link_document_without_narrowing``'s twin for a meeting, likewise without the narrowing."""
    return ApplicationMeeting.objects.create(application=application, meeting=meeting)


def link_documents_of_known_and_strange_kinds(application) -> list[ApplicationDocument]:
    """Links of two known kinds and three a route would refuse: two kinds outside the vocabulary,
    linked at one instant, and a blank kind. Only a write that skips the routes stores such a kind,
    as ``ApplicationDocument.objects.create()`` does here: the model and the database accept any
    text. Benjamin ruled that such a link is tolerated and sorts after the four kinds (C-12,
    "Addition, S2-5", "Ruled after the reviews").

    The strange links are linked before the known ones, so an order by time alone would put them
    first. Returns the links in the documented order: the known kinds, then the strange ones by link
    time, the two at one instant by document id."""
    now = timezone.now()
    early, middle, late = (now - datetime.timedelta(hours=hours) for hours in (3, 2, 1))

    def link(kind, at):
        made = link_document_without_narrowing(
            application, make_document(application.owner, title=f"Synthetic link, kind {kind or 'blank'}"), kind
        )
        ApplicationDocument.objects.filter(pk=made.pk).update(linked_at=at)
        made.linked_at = at
        return made

    known = [link(APPLICATION_DOCUMENT_JOB_AD, late), link(APPLICATION_DOCUMENT_OTHER, late)]
    tied = sorted([link("portfolio", early), link("legacy", early)], key=lambda made: str(made.document_id))
    return [*known, *tied, link("", middle)]


def link_job_ad(application, **fields) -> ApplicationDocument:
    """Give ``application`` what CR-02 requires before it may be marked Applied: a job ad its owner
    reads, with text, linked as kind ``job_ad`` (Benjamin's ruling 1 for S2-3). The legitimate way
    for a test to reach Applied: link this, then change the status. Set down directly, so the ad
    keeps the visibility it was made with (``link_document_without_narrowing``)."""
    return link_document_without_narrowing(application, make_document(application.owner, **fields), APPLICATION_DOCUMENT_JOB_AD)
