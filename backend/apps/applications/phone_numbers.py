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
for a refusal; ``normalise_phone_number`` raises Django's ``ValidationError`` instead, with a code
that names the refusal, and is what ``PhoneNumber.save()`` and S2-2's serializers call.

**One more refusal, on the server only: a letter that would be read as a digit** (Benjamin's
ruling for S2-2; C-13, "Known and accepted"). libphonenumber reads letters as keypad digits, as on
a phone: "0491 570 156 mob" becomes +61491570156662, a number the contact will never call from.
So once the library has parsed the input (rule 3), the server refuses it if the library turned a
letter into a digit. That is exactly when the part of the input it reads as the number, with any
extension already taken off, holds three or more letters: its own ``_normalize`` converts letters
only then, "to lessen the risk that such letters are typos". Everything else about letters is the
library's, unchanged:

- an extension marker ("ext. 23", "x23", "extension 23", "#23") is taken off before the letters
  are counted, and the extension is dropped, as rule 7 says, so the shared cases with extensions
  still pass;
- text before the number ("Mob: 0491 570 156") is not part of what the library reads as the
  number, so it is dropped, nothing is refused and the number stored is the one typed;
- one or two letters are dropped rather than converted, so this rule refuses nothing, and what is
  left is judged like any other number. After the number ("0491 570 156 mb") the dropped letters
  lose nothing. Inside it, the digits they stood for are lost, and what remains is usually no
  longer a possible number and is refused by rules 4 to 6 (``invalid_phone_number``): "0491 5P0
  156" is. Only when what remains is still possible is it stored, short, with its ``valid`` flag
  false: "0491 570 1JM" is stored as "+614915701". (On a keypad both examples spell the fiction
  mobile 0491 570 156.);
- a number written in letters, three or more of them, is refused even when the keypad would spell
  the right digits: "0491 5P0 1JM" reads as +61491570156 and is refused all the same, because the
  rule is about letters being read as digits, not about which digits they make.

The check reads two of the library's private names, ``_build_national_number_for_parsing`` and
``_maybe_strip_extension``, and its private pattern ``_VALID_ALPHA_PHONE_PATTERN``, because they
are the steps ``parse`` itself takes and no public function exposes them. The version is pinned
(``requirements.in``, and ``test_phone_agreement.py`` against the phone's), and
``apps/applications/tests/test_phone_numbers.py`` checks the refusals and the extension forms, so
an upgrade that moved any of them fails there.

**The phone's normaliser has no such rule, and that changes nothing for matching.** The phone
normalises only an incoming call's number, which never holds letters, so for every number it
compares the two normalisers still give the same string. The rule decides only what may be
stored. ``shared/phone-number-cases.json`` holds no letter cases, because its cases are the ones
both sides must answer alike; the server's own tests hold them.

**Validity is reported, never required** (Benjamin's ruling for S2-2). ``is_valid_e164`` says
whether libphonenumber considers a stored number valid, not merely possible. Every number in a
route's response carries it, computed when the response is built and never stored, so the web
app can warn about a number typed a few digits short (rule 4's consequence) without refusing it.
Every number on the phone's fiction-number allow-list is valid with 9.0.44.

**What the library is given.** Only a string. No input reaches the database: only the E.164
result is stored, which is ``+`` and digits, so a NUL byte or a lone surrogate in what was typed
cannot reach a column (D-54's concern). The library refuses input longer than 250 characters
itself, before any work, and the letters check runs only on input the library has parsed.
"""

import phonenumbers
from django.core.exceptions import ValidationError
from phonenumbers import NumberParseException, PhoneNumberFormat, PhoneNumberType, ValidationResult
from phonenumbers import phonenumberutil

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

# The two refusals ``normalise_phone_number`` names. Neither message repeats what was typed, so
# either is safe to return or log as it is.
NOT_NORMALISABLE_CODE = "invalid_phone_number"
NOT_NORMALISABLE_MESSAGE = "Enter the whole phone number, with its area code or country code."
LETTERS_CODE = "letters_in_phone_number"
LETTERS_MESSAGE = (
    "Letters in this number would be read as keypad digits. Type the number in digits; an "
    'extension such as "ext. 23" may follow it.'
)


def letters_read_as_digits(raw: str) -> bool:
    """Whether libphonenumber would turn letters in ``raw`` into digits (the server-only rule).

    The steps ``phonenumbers.parse`` takes before it normalises: the part of the input it reads as
    the number, then that part without its extension, which ``_normalize`` converts only when it
    holds three or more letters. Called only on input ``parse`` accepted, so it is a string of at
    most 250 characters that the first step does not refuse.
    """
    national = phonenumberutil._build_national_number_for_parsing(raw)
    _extension, number_part = phonenumberutil._maybe_strip_extension(national)
    return phonenumberutil._VALID_ALPHA_PHONE_PATTERN.fullmatch(number_part) is not None


def _decide(raw: str | None) -> tuple[str | None, str | None]:
    """``(the E.164 form, None)``, or ``(None, the code of the refusal)``."""
    if raw is None or not raw.strip():
        return None, NOT_NORMALISABLE_CODE  # rule 1
    try:
        number = phonenumbers.parse(raw, PHONE_NUMBER_DEFAULT_REGION)  # rule 3
    except NumberParseException:
        return None, NOT_NORMALISABLE_CODE
    if letters_read_as_digits(raw):
        return None, LETTERS_CODE  # the server-only rule
    if phonenumbers.is_possible_number_with_reason(number) != ValidationResult.IS_POSSIBLE:
        return None, NOT_NORMALISABLE_CODE  # rule 4
    if (
        phonenumbers.is_possible_number_for_type_with_reason(number, PhoneNumberType.FIXED_LINE)
        == ValidationResult.IS_POSSIBLE_LOCAL_ONLY
    ):
        return None, NOT_NORMALISABLE_CODE  # rule 5
    if number.country_code == AUSTRALIA_COUNTRY_CODE and phonenumbers.national_significant_number(
        number
    ).startswith(AUSTRALIAN_TRUNK_PREFIX):
        return None, NOT_NORMALISABLE_CODE  # rule 6
    return phonenumbers.format_number(number, PhoneNumberFormat.E164), None  # rule 7


def to_e164(raw: str | None) -> str | None:
    """The number's E.164 form, or ``None`` when the policy above refuses it."""
    return _decide(raw)[0]


def normalise_phone_number(raw: str | None) -> str:
    """The number's E.164 form; a number the policy refuses raises ``ValidationError``, coded
    ``LETTERS_CODE`` for the server-only rule and ``NOT_NORMALISABLE_CODE`` for every other.

    The message does not repeat what was typed, so it is safe to log or return as it is.
    """
    e164, refusal = _decide(raw)
    if refusal == LETTERS_CODE:
        raise ValidationError(LETTERS_MESSAGE, code=LETTERS_CODE)
    if e164 is None:
        raise ValidationError(NOT_NORMALISABLE_MESSAGE, code=NOT_NORMALISABLE_CODE)
    return e164


def is_valid_e164(e164: str) -> bool:
    """Whether libphonenumber considers a stored number valid, not merely possible.

    Reported beside every number a route returns, and never a reason to refuse one. A value that
    does not parse, which only a write that went around ``PhoneNumber.save()`` could store, is
    reported as not valid.
    """
    try:
        return phonenumbers.is_valid_number(phonenumbers.parse(e164, None))
    except NumberParseException:
        return False
