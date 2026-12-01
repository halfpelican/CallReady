"""CallReady's applications: Application, Contact, PhoneNumber and StatusEvent (CR-01, S2-1).

docs/schema-v1.md section 1 has the four tables, marked CallReady's. The phone keeps a read cache
of the first three (C-12), so their fields follow the phone's ``ApplicationEntity``,
``ContactEntity`` and ``PhoneNumberEntity``, with the platform's UUID keys (``uuid_primary_key``)
and an application's creation time, which C-12 needs for "most recent". A text field the phone
holds as nullable is blank here when not recorded, the platform's convention for text; a date it
holds as nullable is null.

**Owner only** (Benjamin's ruling for S2-1). An application belongs to the user who created it.
It is not scoped by role and carries no ``visible_to_roles``: the routes that enforce the owner
rule are S2-2's. ``owner`` is protected on delete, as ``Document.uploaded_by`` is, so a user who
owns applications cannot be deleted. Deleting them first is a deliberate act, never a side effect.

**An application's status, and the write paths that go around its rules.** Two rules, both on the
model:

1. **Creating an application writes its first StatusEvent**, number 1, in the same transaction as
   the row: from blank to the status it was created with, by its owner, at its creation time
   (``Application.save()`` on insert, which ``objects.create()`` reaches).
2. **A change of status goes through ``Application.change_status()``**, which locks the row,
   writes the new status and its StatusEvent, numbered one past the last, in one transaction,
   and writes nothing, and takes no number, when the status asked for is the one already stored.

These write paths go around them. Nothing in the repository uses any of them on an application
today, apart from the tests that pin them, and S2-2's routes must not. None of them writes an
event, so none takes a sequence number: the numbers stay without gaps, and what goes missing is
the change itself, which the next event shows only as a ``from_status`` unlike the last
``to_status``.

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

**Why these are named rather than closed.** The status history is a record for the user, not a
security control, and no permission depends on it, so a route that skipped it would lose a line of
the timeline and expose nothing. Some could be closed: ``update()``, ``bulk_update()`` (which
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
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max
from django.utils import timezone

from apps.applications.phone_numbers import E164_MAX_LENGTH, normalise_phone_number
from apps.core.constants import (
    APPLICATION_SOURCE_VALUES,
    APPLICATION_STATUS_VALUES,
    DEFAULT_APPLICATION_STATUS,
    DEFAULT_CONTACT_NAME,
)
from apps.core.models import NAME_MAX_LENGTH, uuid_primary_key, vocabulary_field

# A job ad's address. 2,048 is the most Django's URLValidator accepts, so a URL it accepts always
# fits; job boards' addresses carry tracking parameters and outgrow URLField's default of 200.
SOURCE_URL_MAX_LENGTH = 2048

# The sequence number of an application's first StatusEvent; each later one takes the next.
FIRST_STATUS_EVENT_SEQUENCE = 1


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

        An update is Django's own save, and writes whatever ``status`` the instance holds with no
        event: the module docstring's first bypass.
        """
        if not self._state.adding:
            return super().save(*args, **kwargs)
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
