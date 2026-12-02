"""CallReady's applications: Application, Contact, PhoneNumber and StatusEvent (CR-01, S2-1), and
the snapshot's links, ApplicationDocument and ApplicationMeeting (CR-02, S2-3). Also the phone's
sign-in, DeviceToken (CR-06, S2-4), which belongs to a user rather than to an application and is
here because CallReady's tables and the checks that scan its code live in this app; its own
docstring, at the end, and ``apps/applications/device_tokens.py`` describe it.

docs/schema-v1.md section 1 has the seven tables, marked CallReady's. The phone keeps a read cache
of the first three (C-12), so their fields follow the phone's ``ApplicationEntity``,
``ContactEntity`` and ``PhoneNumberEntity``, with the platform's UUID keys (``uuid_primary_key``)
and an application's creation time, which C-12 needs for "most recent". A text field the phone
holds as nullable is blank here when not recorded, the platform's convention for text; a date it
holds as nullable is null.

**Owner only** (Benjamin's ruling for S2-1). An application belongs to the user who created it.
It is not scoped by role and carries no ``visible_to_roles``: the routes that enforce the owner
rule are S2-2's. ``owner`` is protected on delete, as ``Document.uploaded_by`` is, so a user who
owns applications cannot be deleted. Deleting them first is a deliberate act, never a side effect.

**An application's status, and the write paths that go around its rules.** Three rules, all on the
model:

1. **Creating an application writes its first StatusEvent**, number 1, in the same transaction as
   the row: from blank to the status it was created with, by its owner, at its creation time
   (``Application.save()`` on insert, which ``objects.create()`` reaches).
2. **A change of status goes through ``Application.change_status()``**, which locks the row,
   writes the new status and its StatusEvent, numbered one past the last, in one transaction,
   and writes nothing, and takes no number, when the status asked for is the one already stored.
3. **Applied needs the job ad's text** (CR-02, S2-3; Benjamin's rulings 1 and 4): an application
   reaches Applied only while it links a document of kind ``job_ad`` whose stored extracted text is
   not blank, and its owner's role can read that document (``Application.has_job_ad_text()``).
   ``change_status()`` checks it under the row lock it already takes, and raises
   ``ValidationError`` with the code ``job_ad_required``, writing nothing; a "change" to Applied
   when Applied is already stored still writes nothing and is not refused. An insert with the
   status Applied is refused the same way by ``save()``, since a row not yet written can link
   nothing. No other status needs the ad.

These write paths go around them. Nothing in the repository uses any of them on an application
today, apart from the tests that pin them, and S2-2's and S2-3's routes must not. None of them
writes an event, so none takes a sequence number: the numbers stay without gaps, and what goes
missing is the change itself, which the next event shows only as a ``from_status`` unlike the last
``to_status``. **They also go around rule 3**: each can store Applied on an application with no
job ad, or with one whose text is blank (``save()`` of an edited status pinned by
``test_save_of_an_edited_status_to_applied_goes_around_the_job_ad_rule``, ``update()`` by
``test_queryset_update_to_applied_goes_around_the_job_ad_rule``). So does a ``bulk_create()`` of
rows already Applied, which skips the refusal in ``save()``. The one exception is an
``update_or_create()`` that creates its row: that is an insert through ``save()``, refused as any
insert as Applied is; one that updates goes around.

- ``save()`` on an existing row writes whatever ``status`` the instance holds, with no event:
  a status edited in memory (pinned by
  ``test_save_with_an_edited_status_writes_it_with_no_event``), and equally a stale instance,
  loaded before someone else's ``change_status()``, whose full save writes the old status back.
  A route that edits an application's other fields should save them with
  ``save(update_fields=[...])`` naming no ``status``.
- ``save()`` on an instance whose ``_state.adding`` is False but whose row is gone inserts a new
  row with no first event, because ``save()`` writes the first event only when ``_state.adding``
  is True. That covers a loaded instance whose pk is cleared to copy it without setting
  ``_state.adding = True`` (Django's own recipe for copying sets it), an instance saved again
  after its ``delete()``, and one whose row someone else deleted.
- ``QuerySet.update(status=...)`` (pinned by
  ``test_queryset_update_of_status_writes_no_event``) and ``bulk_update()``.
- ``update_or_create()`` with a status in ``defaults``, which ends in ``save()``, and an upsert,
  ``bulk_create(update_conflicts=True)`` naming ``status``.
- ``bulk_create()`` of new applications, which writes no first event at all. Their first
  ``change_status()`` then writes event 1 (pinned by
  ``test_an_application_with_no_events_numbers_its_first_change_1``).
- ``loaddata``'s raw save and a direct ``save_base()`` call, which skip ``save()``; a historical
  model in a ``RunPython`` data migration; raw SQL.

Two writes to the history itself go around the numbering. A StatusEvent created directly, rather
than by these two writers, gets no number from the model, and ``StatusEvent``'s docstring says what
the database does with it. A StatusEvent deleted directly (its own ``delete()``, or a
``QuerySet.delete()``) breaks the numbering, so "no gaps" holds only while events are deleted
with their application: deleting an event other than the last leaves a gap, and deleting the last
frees its number for reuse by the next change.

Rule 3 has gaps of its own that are not write paths. It holds when the status is written, not
afterwards: deleting the job ad through the platform's routes removes its link (CASCADE, Benjamin's
ruling 3), and a reprocess that leaves the ad without text removes that text, its link kept; either
way the application keeps Applied. A job ad later narrowed out of its owner's scope leaves an
application already Applied at Applied; it stops counting for the next change to Applied.

**Why these are named rather than closed.** The status history is a record for the user, not a
security control, and no permission depends on it, so a route that skipped it would lose a line of
the timeline and expose nothing. Rule 3 is not a security control either: it keeps the user's
record honest, and a bypass of it shows no one anything they could not already read. Some could be closed: ``update()``, ``bulk_update()`` (which
Django implements through ``update()``) and the upsert, by a custom QuerySet that writes the
events, as ``apps/core/visibility.py``'s ``VisibilityCascadeQuerySet`` re-stamps chunks for the
same three routes. The first, an ordinary ``save()``, could be closed two ways: by the model
remembering the status it was loaded with, a shadow copy that ``refresh_from_db()`` can
invalidate and that ``visibility.py`` avoids too; or by ``save()`` reading the stored status under
a row lock, as ``change_status()`` does, at the cost of one more locked query on every save.
``loaddata``, ``save_base()``, a ``RunPython`` historical model and raw SQL are left open in
``visibility.py`` as well.

**A number is normalised when it is saved** (SPEC section 6): ``PhoneNumber.save()`` stores the
E.164 form and refuses a number that has none (``apps/applications/phone_numbers.py``). The same
routes go around that: ``QuerySet.update(e164=...)``, ``bulk_update()``, ``bulk_create()``, an
upsert, ``loaddata``, ``save_base()``, a ``RunPython`` historical model and raw SQL (``update()``
pinned by ``test_queryset_update_of_e164_is_not_normalised``).

These are not harmless the way the status bypasses are. The phone compares numbers as exact text,
so a number stored without normalising would silently never match a call (C-12). They are left
open because nothing in the repository writes a number by any of them, and the rule is that
nothing does. Every writer of numbers goes through ``PhoneNumber.save()`` or
``normalise_phone_number()``, S2-2's serializers and S2-6's demo loader among them. A custom
QuerySet could close ``update()``, ``bulk_update()``, ``bulk_create()`` and the upsert as above,
and a check constraint on the column's shape would catch most of them in the database. Neither is
built.

**The snapshot: documents and meetings linked to an application** (CR-02, S2-3; C-05, C-13).
``ApplicationDocument`` links a platform ``Document`` with a kind, ``ApplicationMeeting`` a
``Meeting``. The document or meeting stays scoped by role through ``visible_to_roles``
(invariants 1 and 3), and the application stays owner only. **Linking narrows the target to the
owner's role and never widens it** (C-15, S2-3b): ``apps/applications/links.py``'s
``link_document`` and ``link_meeting`` write the narrowing through the model, so the chunks follow,
in the same transaction as the link, refuse under the item's row lock a narrowed list that would
widen, and the routes link only through them. **These models do not
narrow.** ``ApplicationDocument.objects.create()``, ``ApplicationMeeting.objects.create()``, their
``bulk_create()``, ``loaddata`` and raw SQL link without narrowing, leaving the target as visible as
it was; the tests' builders use ``create()`` for that reason, to set up a link apart from the
narrowing. Removing a link, or deleting the application, widens nothing back. The routes and
``Application.has_job_ad_text()`` read a link's target only through the platform's
``scoped_documents`` or ``scoped_meetings`` (D-53), and to the routes a link whose target the
caller's role cannot read is not there (``apps/api/application_views.py``). Code outside them, a
shell or a test, can read a link's target unscoped; nothing here prevents it.

- **Deleting the document or meeting removes its links** (CASCADE on the link's foreign key;
  Benjamin's ruling 3). The platform's delete code is unchanged, its reply says nothing about
  applications, and the application keeps its status. Neither reverse relation has a name
  (``related_name="+"``), so nothing reached from a ``Document`` or a ``Meeting`` leads to an
  application.
- **At most one link of each snapshot kind** (``job_ad``, ``resume``, ``cover_letter``) per
  application, by a conditional unique constraint; any number of ``other``. One document links an
  application once, whatever its kind. A document or meeting may link several applications: a
  uniqueness across applications would refuse the second owner's link, and so tell them of the
  first's. Since C-15 the second owner's link narrows it to their role, which hides it from a first
  owner whose role then reads it no longer; that owner's link becomes a hidden one.
- **The snapshot lock** (Benjamin's ruling 2): the routes do not remove a link of a snapshot kind
  unless the application is a Draft (``ApplicationDocument.locked_at()``). This is the routes' rule,
  not a refusal in the model: the routes check it before they delete. ``link.delete()``,
  ``QuerySet.delete()``, an ``update()`` of ``kind`` to ``other`` followed by a delete,
  ``loaddata``, raw SQL and a historical model in a ``RunPython`` migration all go around it; so
  do the cascades from deleting the document or the application, by design. A refusal inside
  ``delete()`` would catch only the first of those and none of the cascades, and the cascades must
  go through. The lock is also only as firm as the status: any status may change to Draft (C-13),
  and the history records that change.
- **The caps** (``MAXIMUM_DOCUMENTS_PER_APPLICATION``, ``MAXIMUM_MEETINGS_PER_APPLICATION``) are the
  routes', as the contact cap is. The tables have no such limit, and nor do these models.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max, Q
from django.utils import timezone

from apps.applications.phone_numbers import E164_MAX_LENGTH, normalise_phone_number
from apps.core.constants import (
    APPLICATION_APPLIED,
    APPLICATION_DOCUMENT_JOB_AD,
    APPLICATION_DOCUMENT_KINDS,
    APPLICATION_DRAFT,
    APPLICATION_SOURCE_VALUES,
    APPLICATION_STATUS_VALUES,
    DEFAULT_APPLICATION_STATUS,
    DEFAULT_CONTACT_NAME,
    DEVICE_NAME_MAX_LENGTH,
    SNAPSHOT_DOCUMENT_KINDS,
)
from apps.core.models import NAME_MAX_LENGTH, uuid_primary_key, vocabulary_field
from apps.documents.models import ExtractedContent
from apps.retrieval.scoping import permission_scope, scoped_documents

# A job ad's address. 2,048 is the most Django's URLValidator accepts, so a URL it accepts always
# fits; job boards' addresses carry tracking parameters and outgrow URLField's default of 200.
SOURCE_URL_MAX_LENGTH = 2048

# The sequence number of an application's first StatusEvent; each later one takes the next.
FIRST_STATUS_EVENT_SEQUENCE = 1

# A SHA-256 digest written in hex: a device token's hash, and the fingerprint of a stored password.
SHA256_HEX_LENGTH = 64

# CR-02's rule for Applied (S2-3): the code and message of the ValidationError that change_status()
# and an insert as Applied raise. The message is the same whatever the reason, no job ad linked, one
# whose text is blank or one the owner can no longer read, so it tells nobody which.
JOB_AD_REQUIRED_CODE = "job_ad_required"
JOB_AD_REQUIRED_MESSAGE = (
    "An application is marked Applied only once it links a job ad, a document of kind job_ad whose "
    "text has been extracted."
)


class Application(models.Model):
    """One job application (CR-01): the phone's ``ApplicationEntity``, plus its owner, the
    server's id and the times it was created and last changed. See the module docstring for the
    owner rule and for how its status changes."""

    id = uuid_primary_key("application_id")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="applications",
    )
    role_title = models.CharField(max_length=NAME_MAX_LENGTH)
    employer = models.CharField(max_length=NAME_MAX_LENGTH)
    # Free text, for example "Internship" or "Graduate", as on the phone.
    role_type = models.CharField(max_length=NAME_MAX_LENGTH, blank=True)
    # Blank means not recorded (Benjamin's ruling for S2-1).
    source = vocabulary_field(APPLICATION_SOURCE_VALUES, blank=True)
    source_url = models.URLField(max_length=SOURCE_URL_MAX_LENGTH, blank=True)
    # Written on insert and by change_status(); see the module docstring.
    status = vocabulary_field(APPLICATION_STATUS_VALUES, default=DEFAULT_APPLICATION_STATUS)
    applied_on = models.DateField(null=True, blank=True)
    closes_on = models.DateField(null=True, blank=True)  # many ads have none
    # Text with no limit: an after-call note may set it (C-12 leaves that to S6-4).
    next_step = models.TextField(blank=True)
    next_step_due = models.DateField(null=True, blank=True)
    resume_version_label = models.CharField(max_length=NAME_MAX_LENGTH, blank=True)
    notes = models.TextField(blank=True)
    # C-12: "most recent" on the phone comes from this, not from the id, which is random.
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "applications"

    def __str__(self):
        return f"{self.role_title}, {self.employer}"

    def save(self, *args, **kwargs):
        """Save; on insert, also write the first StatusEvent, in the same transaction.

        An insert with the status Applied raises ``ValidationError`` (``job_ad_required``) and
        writes nothing: a row not yet written links no job ad (the module docstring's rule 3). An
        update is Django's own save, and writes whatever ``status`` the instance holds with no
        event and no check: the module docstring's first bypass.
        """
        if not self._state.adding:
            return super().save(*args, **kwargs)
        if self.status == APPLICATION_APPLIED:
            raise ValidationError(JOB_AD_REQUIRED_MESSAGE, code=JOB_AD_REQUIRED_CODE)
        with transaction.atomic():
            super().save(*args, **kwargs)
            StatusEvent.objects.create(
                application=self,
                sequence=FIRST_STATUS_EVENT_SEQUENCE,
                from_status="",
                to_status=self.status,
                changed_at=self.created_at,
                changed_by_id=self.owner_id,
            )

    def change_status(self, new_status: str, *, changed_by) -> "StatusEvent | None":
        """Change the status and record it: the one model-level write of a status change.

        In one transaction: lock this application's row, read the status stored there, and if
        ``new_status`` differs, write it, with ``updated_at``, and a StatusEvent from the stored
        status to ``new_status`` by ``changed_by``, numbered one past the application's last
        event. Returns that event, or ``None`` when ``new_status`` is the status already stored,
        in which case nothing is written and no number is taken. Either way the instance's
        ``status`` is ``new_status`` afterwards.

        The comparison is with the stored status, not the instance's, and the row is locked while
        it is made and while the last number is read: two changes at once are applied one after
        the other, each event's ``from_status`` is the status its change replaced, and no two take
        the same number. ``new_status`` outside ``APPLICATION_STATUS_VALUES`` raises
        ``ValidationError`` and writes nothing.

        **A change to Applied needs the job ad's text** (CR-02; the module docstring's rule 3):
        unless ``has_job_ad_text()`` holds, read under the same lock, it raises ``ValidationError``
        with the code ``job_ad_required`` and writes nothing. Applied already stored is the
        ``None`` above, checked first, so it is never refused. A caller that answers a client
        checks the rule itself before calling, as ``POST /api/applications/{id}/status`` does, so
        that this refusal never reaches the client as a 500.
        """
        if new_status not in APPLICATION_STATUS_VALUES:
            raise ValidationError(
                {"status": ValidationError("Not an application status.", code="invalid_choice")}
            )
        with transaction.atomic():
            stored = (
                Application.objects.select_for_update()
                .values_list("status", flat=True)
                .get(pk=self.pk)
            )
            if stored == new_status:
                self.status = stored
                return None
            if new_status == APPLICATION_APPLIED and not self.has_job_ad_text():
                raise ValidationError(JOB_AD_REQUIRED_MESSAGE, code=JOB_AD_REQUIRED_CODE)
            # Read under the lock taken above, so a concurrent change waits for this one to commit
            # and then reads the number this one wrote: under READ COMMITTED, Postgres's default
            # and the one config/settings.py leaves in place, each statement sees what had
            # committed when it began. No events at all, which only a bypass leaves
            # (bulk_create), makes this change the first.
            last = StatusEvent.objects.filter(application_id=self.pk).aggregate(
                last=Max("sequence")
            )["last"]
            now = timezone.now()
            Application.objects.filter(pk=self.pk).update(status=new_status, updated_at=now)
            event = StatusEvent.objects.create(
                application=self,
                sequence=FIRST_STATUS_EVENT_SEQUENCE if last is None else last + 1,
                from_status=stored,
                to_status=new_status,
                changed_at=now,
                changed_by=changed_by,
            )
        self.status = new_status
        self.updated_at = now
        return event

    def has_job_ad_text(self) -> bool:
        """Whether this application may be marked Applied (CR-02; Benjamin's ruling 1 for S2-3).

        True when it links a document of kind ``job_ad`` that its owner's role can read now, and
        that document's stored extracted text is not blank. The text is the newest
        ``ExtractedContent`` row, newest by ``extracted_at`` with the primary key breaking a tie,
        as the document's detail view and FR-10's classify read it (``apps/api/repository.py``,
        ``extracted_text_of``), and "blank" is FR-10's test for it, nothing left once whitespace is
        stripped. Ingestion writes that row only for a document Indexed, Partially indexed or
        Indexing failed; any other status has none.

        **Read as the owner reads it.** The job ad is read through ``scoped_documents`` for the
        owner's role, re-read from the database (``permission_scope``), so an ad the owner can no
        longer read does not count, and the refusal is the same as for an application with no ad
        at all: a change to Applied tells its caller nothing about a document outside their scope
        (invariant 1). The owner is the only user who reaches an application through the routes,
        so the owner is every route's caller and every ``changed_by`` they pass. The owner is used
        rather than ``changed_by`` because it is always set, where ``changed_by`` may be ``None``
        for a caller with no user to name. S2-6's demo loader passes the owner
        (``apps/applications/demo_data.py``).
        """
        readable = scoped_documents(role_name=permission_scope(self.owner))
        job_ad = (
            ApplicationDocument.objects.filter(
                application_id=self.pk, kind=APPLICATION_DOCUMENT_JOB_AD, document__in=readable
            )
            .values_list("document_id", flat=True)
            .first()
        )
        if job_ad is None:
            return False
        text = (
            ExtractedContent.objects.filter(document_id=job_ad)
            .order_by("-extracted_at", "pk")
            .values_list("extracted_text", flat=True)
            .first()
        )
        return bool(text and text.strip())


class ApplicationDocument(models.Model):
    """A document linked to an application, and what it is to it (CR-02, S2-3): the job ad, the
    resume or the cover letter sent with it, or another document. The module docstring has the
    rules; ``docs/schema-v1.md`` section 1 the table.

    Deleted with its application, and with its document (Benjamin's ruling 3): a document deleted
    through the platform's routes takes its links with it, and the application keeps its status.
    """

    id = uuid_primary_key("application_document_id")
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="document_links"
    )
    # No reverse accessor on Document: nothing reached from a document leads to an application.
    # ``doc_id``, as every other reference to Documents is named (ExtractedContent, DocumentAnalysis).
    document = models.ForeignKey(
        "documents.Document", on_delete=models.CASCADE, db_column="doc_id", related_name="+"
    )
    kind = vocabulary_field(APPLICATION_DOCUMENT_KINDS)
    linked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "application_documents"
        constraints = [
            models.UniqueConstraint(
                fields=["application", "document"], name="application_documents_unique_document"
            ),
            # One job ad, one resume and one cover letter at most; any number of "other".
            models.UniqueConstraint(
                fields=["application", "kind"],
                condition=Q(kind__in=SNAPSHOT_DOCUMENT_KINDS),
                name="application_documents_one_per_snapshot_kind",
            ),
        ]

    def __str__(self):
        return f"{self.kind} of {self.application_id}"

    def locked_at(self, application_status: str) -> bool:
        """Whether the routes refuse to remove this link while the application has
        ``application_status``: a link of a snapshot kind, outside Draft (Benjamin's ruling 2). The
        module docstring names what goes around it."""
        return self.kind in SNAPSHOT_DOCUMENT_KINDS and application_status != APPLICATION_DRAFT


class ApplicationMeeting(models.Model):
    """A meeting linked to an application (CR-02, S2-3): a call or an interview (C-05), or any
    meeting the user files with it. Removable at any status. Deleted with its application, and
    with its meeting (Benjamin's ruling 3). A meeting may link any number of applications."""

    id = uuid_primary_key("application_meeting_id")
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="meeting_links"
    )
    # No reverse accessor on Meeting, for the reason ApplicationDocument.document has none.
    meeting = models.ForeignKey("meetings.Meeting", on_delete=models.CASCADE, related_name="+")
    linked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "application_meetings"
        constraints = [
            models.UniqueConstraint(
                fields=["application", "meeting"], name="application_meetings_unique_meeting"
            ),
        ]

    def __str__(self):
        return f"meeting of {self.application_id}"


class Contact(models.Model):
    """A person or desk connected to one application: the phone's ``ContactEntity``. The same
    recruiter on two applications is two contacts. Deleted with its application.

    **A contact saved without a name is named "Hiring Panel"** (``DEFAULT_CONTACT_NAME``;
    Benjamin's ruling for S2-2). ``save()`` stores the default for a missing, blank or
    whitespace-only name, so every path that saves a contact does the same: S2-2's routes and
    S2-6's loader alike. The user can rename it. The field itself is unchanged and still not
    ``blank``, so ``full_clean()`` reports a blank name as missing; nothing in the routes calls
    it, and changing the field would have needed a migration. ``QuerySet.update()`` and the bulk
    operations go around ``save()`` here too, and can store a blank name.
    """

    id = uuid_primary_key("contact_id")
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="contacts")
    # The label the contact is shown by; it may be a desk such as "Talent team". Never blank once
    # saved: see the docstring.
    name = models.CharField(max_length=NAME_MAX_LENGTH)
    organisation = models.CharField(max_length=NAME_MAX_LENGTH, blank=True)
    role = models.CharField(max_length=NAME_MAX_LENGTH, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        db_table = "contacts"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not (self.name or "").strip():
            self.name = DEFAULT_CONTACT_NAME
        super().save(*args, **kwargs)


class PhoneNumber(models.Model):
    """A contact's phone number: the phone's ``PhoneNumberEntity``. Deleted with its contact.

    ``e164`` holds only the E.164 form: ``save()`` normalises whatever it holds, so a number may be
    given as typed, and refuses one that cannot be normalised with a ``ValidationError``, writing
    nothing. What was typed is not kept. The same number may belong to contacts on several
    applications, as on the phone, but not twice to one contact
    (``phone_numbers_unique_number_per_contact``), compared after normalisation, so "0491 570 156"
    and "+61491570156" are the same number there.
    """

    id = uuid_primary_key("phone_number_id")
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="phone_numbers")
    e164 = models.CharField(max_length=E164_MAX_LENGTH)
    # Free text such as "mobile" or "switchboard", as on the phone.
    label = models.CharField(max_length=NAME_MAX_LENGTH, blank=True)

    class Meta:
        db_table = "phone_numbers"
        constraints = [
            models.UniqueConstraint(
                fields=["contact", "e164"], name="phone_numbers_unique_number_per_contact"
            ),
        ]

    def __str__(self):
        return self.e164

    def save(self, *args, **kwargs):
        self.e164 = normalise_phone_number(self.e164)
        super().save(*args, **kwargs)


class StatusEvent(models.Model):
    """One status an application took: from what, to what, when and by whom (CR-01).

    Written by ``Application.save()`` on insert, with ``from_status`` blank, and by
    ``Application.change_status()``. Deleted with its application. ``changed_by`` is set NULL if
    that user is deleted, so the event outlives them.

    **``sequence`` is the order the events were made in**, and a timeline orders by it, never by
    ``changed_at``: two changes can carry the same ``changed_at``, because Windows clocks tick
    at about 15.6 ms (the reason ``MeetingSummary.run_number`` exists). The first event is 1 and
    each change takes the next number, read under the application's row lock, so the numbers of
    one application have no repeats, and no gaps while events are deleted only with their
    application: deleting an event other than the last leaves a gap, and deleting the last frees
    its number for reuse by the next change (the module docstring). The default ordering is by
    application, then sequence, so an application's ``status_events`` come back in the order they
    were made, and a query across applications keeps each one's events together.

    **The model writes any number of events; the routes cap them.** ``POST
    /api/applications/{id}/status`` refuses a change once an application holds
    ``MAXIMUM_STATUS_EVENTS_PER_APPLICATION`` (200) events, the first included, because every event
    comes back in the application's detail (Benjamin's ruling on S2-2's security review).
    ``change_status()`` itself is not capped: the cap bounds what a client can make the server
    return, and a model-level refusal would be a third kind of error for the model's callers to
    handle, with no gain on that path.

    The model numbers only the events its two writers make. An event created directly, through
    ``objects.create()`` or ``bulk_create()``, gets no number from the model: without one it is
    refused by the database (the column is NOT NULL), and with a number the application already
    has it is refused by ``status_events_unique_sequence_per_application``. A number past the
    last leaves a gap, and the next change continues after it. Such a write takes no lock on the
    application, so if it races a ``change_status()`` that picks the same number, the constraint
    refuses whichever commits second. A ``QuerySet.update()`` that renumbers events is held to
    the same constraint and to nothing else.
    """

    id = uuid_primary_key("status_event_id")
    application = models.ForeignKey(
        Application, on_delete=models.CASCADE, related_name="status_events"
    )
    # 1, 2, 3... per application: the order the events were made in (see the docstring).
    sequence = models.PositiveIntegerField()
    # Blank on an application's first event, which records the status it was created with.
    from_status = vocabulary_field(APPLICATION_STATUS_VALUES, blank=True)
    to_status = vocabulary_field(APPLICATION_STATUS_VALUES)
    # Given by whichever of the two writes made the event, so it equals the application's
    # created_at, or the updated_at change_status() wrote. When it happened, not the order:
    # that is ``sequence``.
    changed_at = models.DateTimeField(default=timezone.now)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column="changed_by",
        related_name="application_status_events",
    )

    class Meta:
        db_table = "status_events"
        ordering = ["application_id", "sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["application", "sequence"],
                name="status_events_unique_sequence_per_application",
            ),
        ]

    def __str__(self):
        return f"{self.from_status or '(new)'} to {self.to_status}"


class DeviceToken(models.Model):
    """One phone's sign-in (CR-06, S2-4): the server's record of a device token (C-02, "Addition,
    S2-4"). ``apps/applications/device_tokens.py`` issues tokens, judges them and authenticates
    with them; ``docs/schema-v1.md`` section 1 has the table.

    **Never the token itself.** ``token_hash`` is the SHA-256, in hex, of the token the sign-in
    route returned once, and a request's token is found by hashing it. ``__str__`` is the device's
    name, so neither the hash nor the fingerprint reaches a log line or an error by way of the row.

    **``password_fingerprint``** is the SHA-256 of the stored password hash the token was issued
    under, taken from the password ``authenticate()`` verified (the design review's third
    constraint). A token whose fingerprint is not the user's stored password's now is dead (ruling
    6), so every way of changing a password ends it without a hook in any of them.

    **``created_at`` and ``last_used_at``** are both written when the token is issued, to the same
    instant, and are never null. ``last_used_at`` then moves forward, at most once an hour, when a
    live token is used (``device_tokens.record_use``). Neither has a default: the one writer,
    ``device_tokens.issue_device_token``, sets both.

    **Deleted with its user (CASCADE), a deliberate exception to D-12's rule that a reference to
    Users is PROTECT: Benjamin's ruling 9 in C-02's "Addition, S2-4".** D-12 protects users so that
    deleting one cannot silently destroy history someone relies on: queries, uploads, status events.
    A device token is not history. It is a credential, and a credential that outlived its account, or
    kept the account from being deleted, would serve no one. No route deletes a user: an account is
    retired by making its password unusable (D-89), which ends every token on it through
    ``is_live``. Users have been deleted outside the routes (D-88, D-89 record it), and the cascade
    covers a deletion made that way.
    """

    id = uuid_primary_key("device_token_id")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_tokens"
    )
    # The label the phone sent, trimmed; the person reads it in the web app's device list.
    name = models.CharField(max_length=DEVICE_NAME_MAX_LENGTH)
    token_hash = models.CharField(max_length=SHA256_HEX_LENGTH, unique=True)
    password_fingerprint = models.CharField(max_length=SHA256_HEX_LENGTH)
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField()

    class Meta:
        db_table = "device_tokens"

    def __str__(self):
        return self.name
