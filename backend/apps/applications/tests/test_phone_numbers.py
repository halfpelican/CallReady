"""A number is normalised to E.164 when it is saved, and one that cannot be is refused (CR-01,
S2-1; SPEC section 6). Every rule of the policy is checked against the file both suites read, in
test_phone_number_cases.py; this file checks what saving does with it."""

import phonenumbers
import pytest
from django.core.exceptions import ValidationError
from phonenumbers import phonenumberutil

from apps.applications.models import PhoneNumber
from apps.applications.phone_numbers import (
    E164_MAX_LENGTH,
    NOT_NORMALISABLE_CODE,
    normalise_phone_number,
    to_e164,
)
from apps.applications.tests.builders import (
    LANDLINE_E164,
    LANDLINE_TYPED,
    MOBILE_E164,
    MOBILE_TYPED,
    make_application,
    make_contact,
    make_phone_number,
)

# One input per refusal, each a fiction number broken in the way the rule catches, or no number.
REFUSED = [
    pytest.param(None, id="null"),
    pytest.param("", id="empty"),
    pytest.param("   ", id="blank"),
    pytest.param("Private", id="a word"),
    pytest.param("1800 160 4011", id="not possible"),
    pytest.param("5550 0000", id="local only"),
    pytest.param("0061 491 570 156", id="Australian number starting 0"),
]


@pytest.fixture
def contact(employee):
    return make_contact(make_application(employee))


@pytest.mark.django_db
def test_a_number_is_stored_in_e164_and_what_was_typed_is_not_kept(contact):
    number = make_phone_number(contact, MOBILE_TYPED, label="mobile")
    assert number.e164 == MOBILE_E164
    assert PhoneNumber.objects.get(pk=number.pk).e164 == MOBILE_E164
    assert not PhoneNumber.objects.filter(e164=MOBILE_TYPED).exists()


@pytest.mark.django_db
def test_editing_a_number_normalises_it_again(contact):
    number = make_phone_number(contact, MOBILE_TYPED)
    number.e164 = LANDLINE_TYPED
    number.save()
    assert PhoneNumber.objects.get(pk=number.pk).e164 == LANDLINE_E164


@pytest.mark.django_db
def test_saving_a_stored_number_again_leaves_it_as_it_is(contact):
    number = make_phone_number(contact, MOBILE_TYPED)
    number.label = "work mobile"
    number.save()
    assert PhoneNumber.objects.get(pk=number.pk).e164 == MOBILE_E164


@pytest.mark.django_db
@pytest.mark.parametrize("typed", REFUSED)
def test_a_number_that_cannot_be_normalised_is_refused_and_nothing_is_written(contact, typed):
    with pytest.raises(ValidationError) as caught:
        PhoneNumber.objects.create(contact=contact, e164=typed)
    assert caught.value.code == NOT_NORMALISABLE_CODE
    assert not PhoneNumber.objects.exists()


@pytest.mark.django_db
def test_an_edit_that_cannot_be_normalised_is_refused_and_the_stored_number_kept(contact):
    number = make_phone_number(contact, MOBILE_TYPED)
    number.e164 = "5550 0000"
    with pytest.raises(ValidationError):
        number.save()
    assert PhoneNumber.objects.get(pk=number.pk).e164 == MOBILE_E164


@pytest.mark.django_db
def test_queryset_update_of_e164_is_not_normalised(contact):
    """A write path the models module docstring names as going around save(): pinned, so that
    the claim is checked. S2-2's routes must save numbers through the model."""
    number = make_phone_number(contact, MOBILE_TYPED)
    PhoneNumber.objects.filter(pk=number.pk).update(e164=LANDLINE_TYPED)
    assert PhoneNumber.objects.get(pk=number.pk).e164 == LANDLINE_TYPED


def test_normalise_phone_number_returns_the_e164_form_or_raises():
    assert normalise_phone_number(MOBILE_TYPED) == MOBILE_E164
    with pytest.raises(ValidationError) as caught:
        normalise_phone_number("5550 0000")
    assert caught.value.code == NOT_NORMALISABLE_CODE


def test_the_refusal_does_not_repeat_what_was_typed():
    with pytest.raises(ValidationError) as caught:
        normalise_phone_number("0061 491 570 156")
    assert "0061" not in " ".join(caught.value.messages)
    assert "491" not in " ".join(caught.value.messages)


@pytest.mark.parametrize(
    "typed",
    [
        pytest.param("\x00", id="NUL"),
        pytest.param("0491\x00570156", id="NUL inside a number"),
        pytest.param("\ud800", id="lone surrogate"),
        pytest.param("9" * 300, id="300 digits"),
        pytest.param("0491 570 156" * 30, id="longer than the library reads"),
    ],
)
def test_input_a_form_could_send_is_refused_without_raising(typed):
    assert to_e164(typed) is None


def test_the_column_fits_any_number_the_library_can_format():
    """1 for the plus, then libphonenumber's own bounds on a country code and a national
    significant number, which it enforces when it parses. If an upgrade raises either, this fails
    here rather than as a database error on save."""
    assert E164_MAX_LENGTH == (
        1 + phonenumberutil._MAX_LENGTH_COUNTRY_CODE + phonenumberutil._MAX_LENGTH_FOR_NSN
    )
    assert PhoneNumber._meta.get_field("e164").max_length == E164_MAX_LENGTH
    longest = max(
        1 + len(str(metadata.country_code)) + max(metadata.general_desc.possible_length)
        for metadata in (
            *(phonenumbers.PhoneMetadata.metadata_for_region(region)
              for region in phonenumbers.SUPPORTED_REGIONS),
            *(phonenumbers.PhoneMetadata.metadata_for_nongeo_region(code)
              for code in phonenumbers.COUNTRY_CODES_FOR_NON_GEO_REGIONS),
        )
        if metadata.general_desc.possible_length
    )
    assert longest <= E164_MAX_LENGTH
