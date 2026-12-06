"""Serializers for CallReady's applications routes (CR-01, S2-2; CR-02, S2-3; C-13).

The routes are in ``apps/api/application_views.py`` and the contract is
``docs/api-contract.md``, "CallReady — CR-01 applications" and "CallReady — CR-02 snapshot". They
live apart from the platform's
``serializers.py`` and ``views.py``, as the platform's newer features live in modules of their own
here, so that a later merge of the platform's code into ``backend/`` does not meet CallReady's in
the same files.

**Validation is here, so that nothing reaches the client as a 500** (C-13). The model raises
Django's ``ValidationError`` from ``PhoneNumber.save()`` and ``Application.change_status()``, which
DRF does not turn into a 400, so every value those would refuse is refused here first: the status
and source choices, every phone number, duplicates within one contact, dates, the URL, the email
and every length. A NUL byte or a lone surrogate in any text field is refused by DRF's own
``CharField`` validators (D-65).

**No object carries its owner.** Every application a caller can reach is their own, so the field
would only echo the requester, and an object that carried an owner would invite a client to send
one (the reasoning of ``ConversationSerializer``). A status event carries no ``changed_by`` for the
same reason: through these routes it is always the owner.

**A linked document or meeting carries what the web page needs and nothing else** (S2-3): its id,
title and, for a document, its format and status, for a meeting its date, and the link's own kind
and time. Never ``file_path`` or ``content_hash``, for the reasons ``DocumentSerializer`` gives,
and never a transcript or extracted text. Every link these serializers are given was read through
the caller's role scope by the view (``application_views.readable_document_links``), so a link
whose target the caller cannot read never reaches them.
"""

import re

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

# NOT_A_CHOICE_MESSAGE is not used below; it is imported so that the name the S2-2 tests import from
# this module stays here.
from apps.api.serializers import CHOICE_MESSAGES, NOT_A_CHOICE_MESSAGE
from apps.applications.models import (
    Application,
    ApplicationDocument,
    ApplicationMeeting,
    Contact,
    PhoneNumber,
    StatusEvent,
)
from apps.applications.phone_numbers import is_valid_e164, normalise_phone_number
from apps.core.constants import (
    APPLICATION_DOCUMENT_KINDS,
    APPLICATION_NEXT_STEP_MAX_LENGTH,
    APPLICATION_NOTES_MAX_LENGTH,
    APPLICATION_STATUS_VALUES,
    MAXIMUM_PHONE_NUMBERS_PER_CONTACT,
)
from apps.core.models import NAME_MAX_LENGTH

# What a client may write on an application, in the order the object lists them. ``status`` is
# written on create and by the status route, never by an edit.
APPLICATION_EDITABLE_FIELDS = (
    "role_title", "employer", "role_type", "source", "source_url", "applied_on", "closes_on",
    "next_step", "next_step_due", "resume_version_label", "notes",
)
APPLICATION_FIELDS = (
    "application_id", "role_title", "employer", "role_type", "source", "source_url", "status",
    "applied_on", "closes_on", "next_step", "next_step_due", "resume_version_label", "notes",
    "created_at", "updated_at",
)

# A PATCH that names no field it may change, as FR-16's action-item edit refuses one.
NOTHING_TO_CHANGE_MESSAGE = "Send at least one field to change."
# Two numbers in one contact's list that are the same number once normalised. Says which entry,
# by its place in the list, and never repeats the number.
DUPLICATE_NUMBER_MESSAGE = "This number is already in this contact's list."
DUPLICATE_NUMBER_CODE = "duplicate_phone_number"


# --- What the routes return ----------------------------------------------------------------------


def contact_order(contact):
    """An application's contacts by name, then id: a contact has no time of its own to order by,
    and its id is random (C-12). Python's own string order, so the same for every database
    collation. Reads ``name`` and ``id`` only, so a ``Contact`` and a named row of its columns
    sort alike: the detail sorts the one and the phone's sync (``apps/api/application_sync.py``,
    S2-5) the other, and the two orders cannot drift."""
    return (contact.name, str(contact.id))


def phone_number_order(number):
    """A contact's numbers by number, then id, for the reason ``contact_order`` gives. Reads
    ``e164`` and ``id`` only, as ``contact_order`` reads its two."""
    return (number.e164, str(number.id))


class PhoneNumberSerializer(serializers.ModelSerializer):
    """A number as stored, in E.164, and whether libphonenumber considers it valid.

    ``valid`` is computed on every read and never stored (Benjamin's ruling for S2-2): a number
    that is possible but not valid is accepted, as the phone accepts it (C-13), and the web app
    may warn about it.
    """

    phone_number_id = serializers.UUIDField(source="id", read_only=True)
    valid = serializers.SerializerMethodField()

    class Meta:
        model = PhoneNumber
        fields = ("phone_number_id", "e164", "label", "valid")
        read_only_fields = fields

    def get_valid(self, number) -> bool:
        return is_valid_e164(number.e164)


class ContactSerializer(serializers.ModelSerializer):
    """A contact with its numbers, ordered by number, then id: a number has no time of its own
    to order by, and its id is random (C-12; ``phone_number_order``)."""

    contact_id = serializers.UUIDField(source="id", read_only=True)
    phone_numbers = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ("contact_id", "name", "organisation", "role", "email", "phone_numbers")
        read_only_fields = fields

    def get_phone_numbers(self, contact):
        numbers = sorted(contact.phone_numbers.all(), key=phone_number_order)
        return PhoneNumberSerializer(numbers, many=True).data


class StatusEventSerializer(serializers.ModelSerializer):
    """One line of the status history. ``from_status`` is blank on the first event."""

    status_event_id = serializers.UUIDField(source="id", read_only=True)

    class Meta:
        model = StatusEvent
        fields = ("status_event_id", "sequence", "from_status", "to_status", "changed_at")
        read_only_fields = fields


class ApplicationSerializer(serializers.ModelSerializer):
    """An application as the list shows it: its own fields, no contacts and no history."""

    application_id = serializers.UUIDField(source="id", read_only=True)

    class Meta:
        model = Application
        fields = APPLICATION_FIELDS
        read_only_fields = fields


class LinkedDocumentSerializer(serializers.ModelSerializer):
    """A document linked to an application, as the detail lists it and the link route returns it
    (S2-3): the document's id, title, format and status, then the link's kind and time. Built
    from a link whose ``document`` the view read through the caller's role scope. ``kind`` is sent
    as stored, as DRF's choice field sends any stored value: a blank or unknown kind, which only a
    write that skips the routes can leave (``UNKNOWN_KIND_POSITION``), comes back as it is."""

    document_id = serializers.UUIDField(read_only=True)
    title = serializers.CharField(source="document.title", read_only=True)
    file_type = serializers.CharField(source="document.file_type", read_only=True)
    status = serializers.CharField(source="document.status", read_only=True)

    class Meta:
        model = ApplicationDocument
        fields = ("document_id", "title", "file_type", "status", "kind", "linked_at")
        read_only_fields = fields


class LinkedMeetingSerializer(serializers.ModelSerializer):
    """A meeting linked to an application (S2-3): the meeting's id, title and date, then the
    link's time. Built from a link whose ``meeting`` the view read through the caller's role
    scope."""

    meeting_id = serializers.UUIDField(read_only=True)
    title = serializers.CharField(source="meeting.title", read_only=True)
    meeting_date = serializers.DateField(source="meeting.meeting_date", read_only=True)

    class Meta:
        model = ApplicationMeeting
        fields = ("meeting_id", "title", "meeting_date", "linked_at")
        read_only_fields = fields


# The order the detail lists linked documents in: the kinds in their vocabulary's order, the job ad
# first, then by when each was linked, then by id, since two links can share an instant (C-12).
KIND_ORDER = {kind: position for position, kind in enumerate(APPLICATION_DOCUMENT_KINDS)}
# Where a link whose kind is blank or not one of the four sorts: after every known kind. Only the
# routes refuse such a kind; the model and the database store any text, as for every fixed list here
# (C-13, "Known and accepted", says so of the status and the source), and so does
# ``links.link_document``, which passes its kind through. No code in the repository writes one.
# Benjamin ruled on 2 December 2026
# that such a link is tolerated (C-12, "Addition, S2-5", "Ruled after the reviews"): before, it made
# this order raise ``KeyError``, and the detail route and the phone's sync answer 500.
UNKNOWN_KIND_POSITION = len(APPLICATION_DOCUMENT_KINDS)


def document_link_order(link):
    """By kind, in the vocabulary's order, a blank or unknown kind after all four; then by when
    each was linked; then by id. Used by the detail route and the phone's sync alike, so the two
    orders cannot drift. Reads ``kind``, ``linked_at`` and ``document_id`` only."""
    return (KIND_ORDER.get(link.kind, UNKNOWN_KIND_POSITION), link.linked_at, str(link.document_id))


def meeting_link_order(link):
    """Oldest meeting first, as the status history reads, then by when each was linked and by
    id."""
    return (link.meeting.meeting_date, link.linked_at, str(link.meeting_id))


class ApplicationDetailSerializer(ApplicationSerializer):
    """An application with its contacts, ordered by name, then id; its status events, ordered by
    ``sequence`` (``StatusEvent``'s default ordering; C-13: never by ``changed_at``); and since
    S2-3 its linked ``documents`` and ``meetings``.

    Built from a prefetched application, with the links in the context as ``document_links`` and
    ``meeting_links`` (``application_views.application_detail``): only the links whose target the
    caller's role can read, which the view, not this serializer, selects. A serializer given no
    links refuses to guess and raises ``KeyError``, rather than reading the application's links
    itself, unscoped."""

    contacts = serializers.SerializerMethodField()
    status_events = StatusEventSerializer(many=True, read_only=True)
    documents = serializers.SerializerMethodField()
    meetings = serializers.SerializerMethodField()

    class Meta(ApplicationSerializer.Meta):
        fields = APPLICATION_FIELDS + ("contacts", "status_events", "documents", "meetings")
        read_only_fields = fields

    def get_contacts(self, application):
        contacts = sorted(application.contacts.all(), key=contact_order)
        return ContactSerializer(contacts, many=True).data

    def get_documents(self, application):
        links = sorted(self.context["document_links"], key=document_link_order)
        return LinkedDocumentSerializer(links, many=True).data

    def get_meetings(self, application):
        links = sorted(self.context["meeting_links"], key=meeting_link_order)
        return LinkedMeetingSerializer(links, many=True).data


# --- What the routes read ------------------------------------------------------------------------


class StrictDateField(serializers.DateField):
    """A date written ``YYYY-MM-DD`` and nothing else.

    DRF's own ``DateField`` reads ISO 8601 through Python's ``date.fromisoformat``, which on Python
    3.12 also takes ``20261120`` and ``2026-W47-5``, and ``strptime("%Y-%m-%d")`` takes ``2026-1-5``.
    The contract promises ``YYYY-MM-DD``, so the text is held to that shape first. The refusal is
    DRF's own message, which names the format and never repeats the input.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("input_formats", ["%Y-%m-%d"])
        super().__init__(**kwargs)

    def to_internal_value(self, value):
        if isinstance(value, str) and not DATE_SHAPE.fullmatch(value):
            self.fail("invalid", format="YYYY-MM-DD")
        return super().to_internal_value(value)


DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# A choice field's refusal, which repeats nothing: DRF's own repeats the value sent, and a value
# holding a lone surrogate then could not be encoded into the reply, which was a 500 (the
# requirements audit of S2-2). Defined since S3-2c in apps/api/serializers.py, where the platform's
# own choice fields use it too, and imported at the top of this module.
APPLICATION_WRITE_KWARGS = {
    "status": {"error_messages": CHOICE_MESSAGES},
    "source": {"error_messages": CHOICE_MESSAGES},
    # Benjamin's ruling on the security review of S2-2: serializer limits, the TEXT columns unchanged.
    "notes": {"max_length": APPLICATION_NOTES_MAX_LENGTH},
    "next_step": {"max_length": APPLICATION_NEXT_STEP_MAX_LENGTH},
}


class ApplicationWriteSerializer(serializers.ModelSerializer):
    """What the create and the edit share: the date fields held to ``YYYY-MM-DD``, the choice
    fields' message that repeats nothing, and the two text limits.

    ``null`` is accepted for an optional date, and clears it; for a text field it is a 400, and
    ``""`` clears an optional text field instead, the platform's convention for text.
    """

    applied_on = StrictDateField(required=False, allow_null=True)
    closes_on = StrictDateField(required=False, allow_null=True)
    next_step_due = StrictDateField(required=False, allow_null=True)


class ApplicationCreateSerializer(ApplicationWriteSerializer):
    """``POST /api/applications``. ``role_title`` and ``employer`` are required; ``status`` may be
    given and is Draft otherwise. The owner is the caller, passed by the view, and never read from
    the body. Creating writes the first status event (``Application.save()``). Whether the owner
    already holds ``MAXIMUM_APPLICATIONS_PER_OWNER`` is the view's question, before this runs."""

    class Meta:
        model = Application
        fields = (*APPLICATION_EDITABLE_FIELDS, "status")
        extra_kwargs = APPLICATION_WRITE_KWARGS


class ApplicationEditSerializer(ApplicationWriteSerializer):
    """``PATCH /api/applications/{id}``: any of the editable fields, never ``status``, which the
    view refuses before this runs (C-13).

    Saved with ``update_fields`` naming the fields sent and ``updated_at``, so the status column
    is never written here: a stale copy of the row cannot write an old status back over a change
    made since (the models module docstring's first bypass).
    """

    class Meta:
        model = Application
        fields = APPLICATION_EDITABLE_FIELDS
        extra_kwargs = APPLICATION_WRITE_KWARGS

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(NOTHING_TO_CHANGE_MESSAGE)
        return attrs

    def update(self, instance, validated_data):
        for name, value in validated_data.items():
            setattr(instance, name, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        return instance


class StatusChangeSerializer(serializers.Serializer):
    """``POST /api/applications/{id}/status``: the status to change to, one of the eight. Whether
    Applied may be reached is the view's question, under the application's lock (S2-3)."""

    status = serializers.ChoiceField(choices=APPLICATION_STATUS_VALUES, error_messages=CHOICE_MESSAGES)


# An id that is not one. This message repeats nothing, and nor does DRF 3.18.1's own UUIDField
# message, "Must be a valid UUID." (rest_framework/fields.py): the field passes it the value, but the
# message has no place for it. Until S3-2c this comment said DRF's message repeated the value sent,
# which was not so. ``StrictUUIDField`` below gives this one sentence both for text that is not an
# id and for a value that is not text at all.
NOT_AN_ID_MESSAGE = "Not a valid id."


class StrictUUIDField(serializers.UUIDField):
    """An id sent as text, and only as text. DRF's own ``UUIDField`` also reads a JSON number as
    ``uuid.UUID(int=...)``, and ``true`` as the id ending in 1; a client that sends either has
    made a mistake, and is told so rather than answered as if it had named an id."""

    default_error_messages = {"invalid": NOT_AN_ID_MESSAGE}

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class DocumentLinkWriteSerializer(serializers.Serializer):
    """``POST /api/applications/{id}/documents``: the document to link and what it is to the
    application, one of ``APPLICATION_DOCUMENT_KINDS``. Both are required. Whether the document
    exists in the caller's scope, is linked already, or takes a kind already held is the view's
    question, under the application's lock; any other key is not a field and is ignored."""

    document = StrictUUIDField()
    kind = serializers.ChoiceField(choices=APPLICATION_DOCUMENT_KINDS, error_messages=CHOICE_MESSAGES)


class MeetingLinkWriteSerializer(serializers.Serializer):
    """``POST /api/applications/{id}/meetings``: the meeting to link, required."""

    meeting = StrictUUIDField()


class PhoneNumberWriteSerializer(serializers.Serializer):
    """One number in a contact's ``phone_numbers`` list, as typed.

    ``number`` is declared by hand, not taken from the model: what was typed ("+61 (0) 491 570 737
    ext. 23") may be longer than the E.164 column, and must reach the normaliser rather than be
    refused for its length (C-13). It is normalised here, so a refusal is a 400 keyed on it, with
    the normaliser's message, which never repeats the number, and its code
    (``invalid_phone_number`` or ``letters_in_phone_number``). The validated data carries the
    number as ``e164``. Any other key in an entry (``e164``, ``contact``) is not a field and is
    ignored, so an entry cannot name a stored value or another contact.

    **``number`` is required even inside a PATCH** (the security review of S2-2). DRF treats every
    field nested under a partial serializer as optional, so ``[{"label": "mobile"}]`` reached
    ``validate`` with no number and raised a ``KeyError``, a 500. ``validate`` now refuses it with
    DRF's own "required" message, keyed on the entry.
    """

    number = serializers.CharField(allow_blank=True, trim_whitespace=False)
    label = serializers.CharField(max_length=NAME_MAX_LENGTH, required=False, allow_blank=True)

    def validate_number(self, value):
        try:
            return normalise_phone_number(value)
        except DjangoValidationError as refusal:
            raise serializers.ValidationError(refusal.messages, code=refusal.code) from None

    def validate(self, attrs):
        if "number" not in attrs:
            raise serializers.ValidationError(
                {"number": [serializers.ErrorDetail(self.fields["number"].error_messages["required"],
                                                    code="required")]}
            )
        attrs["e164"] = attrs.pop("number")
        return attrs


class ContactWriteSerializer(serializers.Serializer):
    """``POST /api/applications/{id}/contacts`` and ``PATCH .../contacts/{contact_id}``.

    Every field is optional. A missing, blank or whitespace-only ``name`` is stored as "Hiring
    Panel" (``Contact.save()``; Benjamin's ruling for S2-2), and so is a ``null`` one: a name sent
    as null is no name. ``phone_numbers`` is the contact's whole list: on a PATCH it replaces the
    numbers the contact has, and leaving the key out leaves them alone. Two entries that are the
    same number once normalised are a 400 on the second, and the list holds at most
    ``MAXIMUM_PHONE_NUMBERS_PER_CONTACT``. A PATCH that names nothing it may change is a 400. The
    application is the one in the path, passed by the view: an ``application`` or
    ``application_id`` in the body is not a field and is ignored.

    ``create`` and ``update`` run inside the view's transaction, under the application's row lock,
    so a contact and its numbers are written together and two requests take turns.
    """

    name = serializers.CharField(
        max_length=NAME_MAX_LENGTH, required=False, allow_blank=True, allow_null=True
    )
    organisation = serializers.CharField(max_length=NAME_MAX_LENGTH, required=False, allow_blank=True)
    role = serializers.CharField(max_length=NAME_MAX_LENGTH, required=False, allow_blank=True)
    email = serializers.EmailField(
        max_length=Contact._meta.get_field("email").max_length, required=False, allow_blank=True
    )
    phone_numbers = PhoneNumberWriteSerializer(
        many=True, required=False, max_length=MAXIMUM_PHONE_NUMBERS_PER_CONTACT
    )

    def validate_phone_numbers(self, numbers):
        """Refuse the second of two entries that are the same number once normalised, keyed on
        its place in the list, the shape DRF 3.18 gives a list's own item errors
        (``LIST_SERIALIZER_ERRORS_AS_DICT``, its default): ``{2: {"number": [...]}}``."""
        seen = set()
        errors = {}
        for index, number in enumerate(numbers):
            if number["e164"] in seen:
                errors[index] = {
                    "number": [serializers.ErrorDetail(DUPLICATE_NUMBER_MESSAGE, code=DUPLICATE_NUMBER_CODE)]
                }
            seen.add(number["e164"])
        if errors:
            raise serializers.ValidationError(errors)
        return numbers

    def validate(self, attrs):
        if self.partial and not attrs:
            raise serializers.ValidationError(NOTHING_TO_CHANGE_MESSAGE)
        return attrs

    def create(self, validated_data):
        numbers = validated_data.pop("phone_numbers", [])
        contact = Contact.objects.create(**validated_data)
        for number in numbers:
            PhoneNumber.objects.create(contact=contact, **number)
        return contact

    def update(self, contact, validated_data):
        numbers = validated_data.pop("phone_numbers", None)
        for name, value in validated_data.items():
            setattr(contact, name, value)
        if validated_data:
            contact.save(update_fields=list(validated_data))
        if numbers is not None:
            contact.phone_numbers.all().delete()
            for number in numbers:
                PhoneNumber.objects.create(contact=contact, **number)
        return contact
