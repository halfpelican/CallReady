"""A saved phone number, normalised to E.164 (CR-01, S2-1; SPEC section 6; C-12).

**Why the server and the phone must agree exactly.** The phone matches an incoming call by
comparing text: it normalises the caller's number and looks it up in the ``e164`` column of its
cache, which holds what this server stored (C-12, "Phone numbers are compared as exact text"). If
the two normalisers ever gave different strings for one number, that contact would stop matching,
silently. So this module applies the phone's policy rule for rule, with the same library at the
same version (``phonenumbers`` 9.0.44 is the Python port of Google's libphonenumber 9.0.44, which
the phone uses), and ``shared/phone-number-cases.json`` at the repository root holds the cases both
suites check: ``apps/applications/tests/test_phone_number_cases.py`` here, and the phone's unit
tests from S4-1.

**The policy**, the phone's ``LibPhoneNumberNormaliser.kt``, numbered as it numbers its rules:

1. ``None``, empty or blank input is refused, without calling the library.
2. The phone decodes a percent-encoded ``tel:`` address first, because that is how Android hands a
   caller's number to the call screener (``tel:%2B61...``). No number reaches the server that way:
   it is typed into a form or sent as JSON. So there is no decoding step here, and the shared cases
   hold no percent-encoded input.
3. ``parse(raw, "AU")``. A number written in national format is read as Australian; one written
   with ``+`` or Australia's international prefix ``0011`` keeps its own country code. Anything the
   library cannot parse (no digits, a word, too long, a bad country code) is refused.
4. The number must be *possible* (the right length for its country), not *valid*. Validity depends
   on number-range data that goes stale between releases, and a real recruiter's number must never
   be refused because of that. ``is_valid_number`` is deliberately not called. One consequence,
   the phone's too: a number missing digits can still be possible, as some shorter Australian
   number, and is then stored without them ("0491 570" is stored as "+61491570").
5. A number that is possible only as a local fixed-line number, without its area code ("5550 0000"),
   is refused: a caller's number always arrives with its area code, so it could never match. This
   needs the fixed-line check because Australia's general possible lengths include 8 digits.
6. An Australian number whose national significant number starts with 0 is refused. In Australia 0
   is only ever the trunk prefix, so this is a mis-written number, typically "0061 ..." (the
   European way of writing +61), which the library would otherwise turn into "+61061...".
7. The result is E.164. An extension ("ext. 23", "x23") is dropped: caller ID never carries one.

Every rule has at least one case in the shared file. ``to_e164`` is the phone's contract, ``None``
for a refusal; ``normalise_phone_number`` raises Django's ``ValidationError`` instead, and is what
``PhoneNumber.save()`` calls and what S2-2's serializers are meant to call.

**What the library is given.** Only a string. No input reaches the database: only the E.164
result is stored, which is ``+`` and digits, so a NUL byte or a lone surrogate in what was typed
cannot reach a column (D-54's concern). The library refuses input longer than 250 characters
itself, before any work.
"""

import phonenumbers
from django.core.exceptions import ValidationError
from phonenumbers import NumberParseException, PhoneNumberFormat, PhoneNumberType, ValidationResult

from apps.core.constants import PHONE_NUMBER_DEFAULT_REGION

# Rule 6. Facts of Australia's numbering plan rather than choices, so they live here, as they do
# in the phone's normaliser, and not in apps/core/constants.py.
AUSTRALIA_COUNTRY_CODE = 61
AUSTRALIAN_TRUNK_PREFIX = "0"

# The longest string ``to_e164`` can return, and so PhoneNumber.e164's column length: 1 for the
# plus, up to 3 digits of country code and up to 17 of national significant number. Those are
# libphonenumber's own bounds (its MAX_LENGTH_COUNTRY_CODE and MAX_LENGTH_FOR_NSN): it refuses a
# longer number when it parses it, so nothing it formats is longer. The longest any region's
# metadata allows in 9.0.44 is 20 characters (Japan). Measured, not assumed, and a test compares
# this with the library's bounds, so an upgrade that raises them fails a test rather than a save.
E164_MAX_LENGTH = 21

NOT_NORMALISABLE_CODE = "invalid_phone_number"
NOT_NORMALISABLE_MESSAGE = "Enter the whole phone number, with its area code or country code."


def to_e164(raw: str | None) -> str | None:
    """The number's E.164 form, or ``None`` when the policy above refuses it."""
    if raw is None or not raw.strip():
        return None  # rule 1
    try:
        number = phonenumbers.parse(raw, PHONE_NUMBER_DEFAULT_REGION)  # rule 3
    except NumberParseException:
        return None
    if phonenumbers.is_possible_number_with_reason(number) != ValidationResult.IS_POSSIBLE:
        return None  # rule 4
    if (
        phonenumbers.is_possible_number_for_type_with_reason(number, PhoneNumberType.FIXED_LINE)
        == ValidationResult.IS_POSSIBLE_LOCAL_ONLY
    ):
        return None  # rule 5
    if number.country_code == AUSTRALIA_COUNTRY_CODE and phonenumbers.national_significant_number(
        number
    ).startswith(AUSTRALIAN_TRUNK_PREFIX):
        return None  # rule 6
    return phonenumbers.format_number(number, PhoneNumberFormat.E164)  # rule 7


def normalise_phone_number(raw: str | None) -> str:
    """The number's E.164 form; a number the policy refuses raises ``ValidationError``.

    The message does not repeat what was typed, so it is safe to log or return as it is.
    """
    e164 = to_e164(raw)
    if e164 is None:
        raise ValidationError(NOT_NORMALISABLE_MESSAGE, code=NOT_NORMALISABLE_CODE)
    return e164
