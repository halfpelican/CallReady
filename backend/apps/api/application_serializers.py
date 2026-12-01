"""Serializers for CallReady's applications routes (CR-01, S2-2; C-13).

The routes are in ``apps/api/application_views.py`` and the contract is
``docs/api-contract.md``, "CallReady — CR-01 applications". They live apart from the platform's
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
"""

import re

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.applications.models import Application, Contact, PhoneNumber, StatusEvent
from apps.applications.phone_numbers import is_valid_e164, normalise_phone_number
from apps.core.constants import (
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
    to order by, and its id is random (C-12)."""

    contact_id = serializers.UUIDField(source="id", read_only=True)
    phone_numbers = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ("contact_id", "name", "organisation", "role", "email", "phone_numbers")
        read_only_fields = fields

    def get_phone_numbers(self, contact):
        numbers = sorted(contact.phone_numbers.all(), key=lambda number: (number.e164, str(number.pk)))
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


class ApplicationDetailSerializer(ApplicationSerializer):
    """An application with its contacts, ordered by name, then id, and its status events,
    ordered by ``sequence`` (``StatusEvent``'s default ordering; C-13: never by ``changed_at``).
    Built from a prefetched application (``application_views.application_detail``)."""

    contacts = serializers.SerializerMethodField()
    status_events = StatusEventSerializer(many=True, read_only=True)

    class Meta(ApplicationSerializer.Meta):
        fields = APPLICATION_FIELDS + ("contacts", "status_events")
        read_only_fields = fields

    def get_contacts(self, application):
        contacts = sorted(application.contacts.all(), key=lambda contact: (contact.name, str(contact.pk)))
        return ContactSerializer(contacts, many=True).data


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
# A choice field's refusal. DRF's own repeats the value sent ('"x" is not a valid choice.'), and a
# value holding a lone surrogate then cannot be encoded into the reply, which was a 500 (the
# requirements audit of S2-2). This one repeats nothing.
NOT_A_CHOICE_MESSAGE = "Not one of the allowed values."
CHOICE_MESSAGES = {"invalid_choice": NOT_A_CHOICE_MESSAGE}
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
    """``POST /api/applications/{id}/status``: the status to change to, one of the eight."""

    status = serializers.ChoiceField(choices=APPLICATION_STATUS_VALUES, error_messages=CHOICE_MESSAGES)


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
