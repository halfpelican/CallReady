"""A number is normalised to E.164 when it is saved, and one that cannot be is refused (CR-01,
S2-1; SPEC section 6). Every rule of the policy is checked against the file both suites read, in
test_phone_number_cases.py; this file checks what saving does with it, and the server-only rule
that file leaves out: a letter read as a digit is refused (Benjamin's ruling for S2-2). Every
number is an allow-listed ACMA fiction number or a visibly broken form of one."""

import re

import phonenumbers
import pytest
from django.core.exceptions import ValidationError
from phonenumbers import phonenumberutil

from apps.applications.models import PhoneNumber
from apps.applications.phone_numbers import (
    E164_MAX_LENGTH,
    LETTERS_CODE,
    LETTERS_MESSAGE,
    NOT_NORMALISABLE_CODE,
    is_valid_e164,
    letters_read_as_digits,
    normalise_phone_number,
    to_e164,
)
from apps.applications.tests.test_phone_number_cases import phones_allow_list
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


# --- The server-only rule: a letter read as a digit is refused (Benjamin's ruling for S2-2) -----

LETTERS_READ_AS_DIGITS = [
    # Every number here is an allow-listed fiction number, broken by the letters in it.
    pytest.param("0491 570 156 mob", id="letters after the number"),
    pytest.param("0491 570 156 (mobile)", id="a word in brackets"),
    pytest.param("+61 491 570 156 Pat", id="a name after the number"),
    pytest.param("0491 5P0 1JM", id="a number written partly in letters"),
    pytest.param("0491 570 156 ext", id="an extension marker with no extension"),
    pytest.param("0491 570 156 abc x23", id="letters before an extension"),
]


def library_alone(raw):
    """What libphonenumber would make of ``raw`` with no rule of ours: its E.164 form, or None."""
    try:
        return phonenumbers.format_number(phonenumbers.parse(raw, "AU"), phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        return None


@pytest.mark.parametrize("typed", LETTERS_READ_AS_DIGITS)
def test_a_letter_that_would_be_read_as_a_digit_is_refused(typed):
    """The reason, shown before the refusal: the library alone turns the letters into digits, so
    the number it would store is not the one it makes of the same text with the letters taken out.
    Then the refusal, with its own code and message."""
    with_letters = library_alone(typed)
    without_letters = library_alone(re.sub(r"[A-Za-z]", "", typed))
    assert with_letters is not None and with_letters != without_letters
    assert letters_read_as_digits(typed)
    assert to_e164(typed) is None
    with pytest.raises(ValidationError) as caught:
        normalise_phone_number(typed)
    assert caught.value.code == LETTERS_CODE
    assert caught.value.messages == [LETTERS_MESSAGE]


def test_letters_are_refused_even_where_the_keypad_spells_the_right_number():
    """"0491 5P0 1JM" spells the fiction mobile +61491570156 on a keypad: refused all the same,
    because the rule is about letters being read as digits, not about which digits they make."""
    assert library_alone("0491 5P0 1JM") == "+61491570156"
    assert to_e164("0491 5P0 1JM") is None


@pytest.mark.parametrize(
    "typed, expected",
    [
        pytest.param("(02) 5550 3170 ext. 23", "+61255503170", id="ext."),
        pytest.param("03 7010 2481 x23", "+61370102481", id="x"),
        pytest.param("03 7010 2481 extension 23", "+61370102481", id="extension"),
        pytest.param("03 7010 2481 #23", "+61370102481", id="hash"),
        pytest.param("Mob: 0491 570 156", "+61491570156", id="a label before the number"),
        pytest.param("0491 570 156 mb", "+61491570156", id="two stray letters after, dropped"),
    ],
)
def test_letters_the_library_does_not_read_as_digits_are_accepted(typed, expected):
    """Extension markers are taken off and the extension dropped; text before the number and one
    or two stray letters after it are dropped by the library itself, so the number stored is the
    one typed."""
    assert not letters_read_as_digits(typed)
    assert normalise_phone_number(typed) == expected


KEYPAD = {letter: digit for digit, letters in {"2": "ABC", "3": "DEF", "4": "GHI", "5": "JKL", "6": "MNO",
                                                "7": "PQRS", "8": "TUV", "9": "WXYZ"}.items()
          for letter in letters}


def keypad_spelling(typed: str) -> str:
    return "".join(KEYPAD.get(character.upper(), character) for character in typed)


@pytest.mark.parametrize("typed", ["0491 570 1JM", "0491 5P0 156", "0491 5P0 1JM"])
def test_the_letter_examples_spell_a_fiction_number_on_a_keypad(typed):
    """Every mixed letter-and-digit example here, decoded on a keypad, is an allow-listed number."""
    assert keypad_spelling(typed) == "0491 570 156"


def test_one_or_two_letters_inside_a_number_are_dropped_and_what_remains_is_judged():
    """No letter is read as a digit, so the letters rule refuses neither; the digits the letters
    stood for are lost, and what remains is judged like any other number. Usually it is no longer
    possible, and is refused by rules 4 to 6; only when it is still possible is it stored, short,
    and then the validity flag is what tells the user."""
    assert not letters_read_as_digits("0491 5P0 156")
    with pytest.raises(ValidationError) as caught:
        normalise_phone_number("0491 5P0 156")
    assert caught.value.code == NOT_NORMALISABLE_CODE

    assert not letters_read_as_digits("0491 570 1JM")
    assert normalise_phone_number("0491 570 1JM") == "+614915701"
    assert not is_valid_e164("+614915701")


@pytest.mark.django_db
def test_saving_a_number_with_letters_read_as_digits_is_refused_and_nothing_is_written(contact):
    """The rule is in the normaliser, so PhoneNumber.save() applies it on every path, not only
    the routes."""
    with pytest.raises(ValidationError) as caught:
        PhoneNumber.objects.create(contact=contact, e164="0491 570 156 mob")
    assert caught.value.code == LETTERS_CODE
    assert not PhoneNumber.objects.exists()


def test_the_refusal_for_letters_does_not_repeat_what_was_typed():
    """It is a fixed text: its one example, "ext. 23", is two digits, and no number typed appears
    in it."""
    with pytest.raises(ValidationError) as caught:
        normalise_phone_number("0491 570 156 mob")
    message = " ".join(caught.value.messages)
    assert message == LETTERS_MESSAGE
    assert not re.search(r"\d{3}", message)
    assert "mob" not in message.lower()


# --- Validity, reported and never required (Benjamin's ruling for S2-2) ------------------------


def test_every_allow_listed_fiction_number_is_valid():
    """All 31 entries of the phone's allow-list, read from AcmaFictionNumbers.kt as the shared
    cases test reads it, so a demo number never comes back flagged."""
    allowed = phones_allow_list()
    assert len(allowed) == 31
    assert sorted(number for number in allowed if not is_valid_e164(number)) == []


@pytest.mark.parametrize("e164", ["+61491570", "+614915701561", "not a number", ""])
def test_a_possible_number_typed_short_or_long_is_not_valid(e164):
    """``+61491570`` is what "0491 570" is stored as (rule 4): possible, so stored, not valid,
    so flagged. A value that does not parse is reported as not valid rather than raising."""
    assert not is_valid_e164(e164)
    if e164.startswith("+"):
        assert to_e164(e164) == e164  # stored all the same
