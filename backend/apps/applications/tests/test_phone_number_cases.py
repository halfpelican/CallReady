"""The server's normaliser against ``shared/phone-number-cases.json`` (CR-01, S2-1; C-12).

The phone matches a call by comparing its normalised number, as text, with the ``e164`` the
server stored. The two normalisers must therefore give the same string for every number, and
this file of cases is how both suites prove it: this test reads it here, and the phone's unit
tests read it from S4-1 (C-12, "Phone numbers are compared as exact text").

**The file's format**, kept simple so that a Kotlin test can read it with any JSON parser: a JSON
list of objects, each with exactly three keys. ``description`` is a short, unique label;
``input`` is what was typed, a string or ``null``; ``expected`` is the E.164 string, or ``null``
for a number that is refused.

**What this file checks:**

- The server's normaliser gives every case its ``expected`` value.
- The format above: the three keys and their types, unique descriptions, and ASCII throughout, so
  no reader depends on an encoding. Nothing is percent-encoded, because the phone decodes ``tel:``
  addresses first and the server has no such step (``apps/applications/phone_numbers.py``, rule 2).
- Every ``expected`` number is on the phone's allow-list of ACMA numbers reserved for fiction, as
  ``android/app/src/test/java/au/com/callready/testing/AcmaFictionNumbers.kt`` computes it. The
  test reads that file and fails if it cannot.
- The cases cover a mobile, a landline, a ``+61`` form, a ``0``-prefixed form, forms with spaces,
  no number (null and blank), and each of the policy's three refusals.
- A missing or unreadable file is a failing test, not a collection error.

**What it does not check:**

- That the phone's normaliser gives the same answers. The Android suite checks that from S4-1.
  At S2-1 it was checked once by hand, by a Java copy of ``LibPhoneNumberNormaliser.kt`` run
  against libphonenumber 9.0.44, which agreed on all 37 cases. That run is not repeated here.
- That the input of each refused case is a broken form of an allow-listed number. Only the
  ``expected`` values are held to the allow-list; the refused inputs were reviewed by hand.
"""

import json
import re
from pathlib import Path

import phonenumbers
import pytest
from django.conf import settings
from phonenumbers import NumberParseException, PhoneNumberType, ValidationResult

from apps.applications.phone_numbers import to_e164
from apps.core.constants import PHONE_NUMBER_DEFAULT_REGION

CASES_FILE = Path(settings.BASE_DIR).parent / "shared" / "phone-number-cases.json"
ALLOW_LIST_FILE = (
    Path(settings.BASE_DIR).parent / "android" / "app" / "src" / "test" / "java" / "au" / "com"
    / "callready" / "testing" / "AcmaFictionNumbers.kt"
)

# Read when the module is imported, because the cases parametrize a test. A missing or unreadable
# file leaves no cases and its error here, and test_the_cases_file_is_present_and_readable fails
# with it, rather than the whole module failing to collect.
try:
    CASES = json.loads(CASES_FILE.read_text(encoding="ascii"))
    LOAD_ERROR = None
except (OSError, ValueError) as error:  # ValueError covers bad JSON and a non-ASCII byte
    CASES = []
    LOAD_ERROR = error


@pytest.fixture
def cases():
    if LOAD_ERROR is not None:
        pytest.fail(f"{CASES_FILE} could not be read: {LOAD_ERROR!r}")
    return CASES


def test_the_cases_file_is_present_and_readable(cases):
    assert isinstance(cases, list) and cases, f"{CASES_FILE} holds no cases"


@pytest.mark.parametrize("case", CASES, ids=[case["description"] for case in CASES])
def test_the_server_normalises_each_case_as_the_file_expects(case):
    assert to_e164(case["input"]) == case["expected"]


def test_each_case_has_exactly_the_three_keys_with_the_right_types(cases):
    for case in cases:
        assert set(case) == {"description", "input", "expected"}, case
        assert isinstance(case["description"], str) and case["description"].strip(), case
        assert case["input"] is None or isinstance(case["input"], str), case
        assert case["expected"] is None or isinstance(case["expected"], str), case


def test_the_descriptions_are_unique(cases):
    descriptions = [case["description"] for case in cases]
    assert len(descriptions) == len(set(descriptions))


def test_the_file_is_ascii_and_nothing_in_it_is_percent_encoded(cases):
    CASES_FILE.read_text(encoding="ascii")  # raises on any other byte
    assert not [case for case in cases if case["input"] and "%" in case["input"]]


# --- The phone's allow-list, read from AcmaFictionNumbers.kt ------------------------------------

QUOTED = re.compile(r'"([^"]*)"')
# Each pattern captures the text that holds one part of the list. A pattern that no longer matches,
# or a part with no values, fails the test: the Kotlin file has changed shape, and an empty
# allow-list must never let the check pass by finding nothing to compare.
ALLOW_LIST_PARTS = {
    "mobiles": r"val mobiles: List<String> = listOf\((.*?)\n\s*\)",
    "landline area codes": r"val landlineBlocks: [^=]*= listOf\(([^)]*)\)\.flatMap",
    "landline blocks": r"\.flatMap \{ area ->\s*listOf\(([^)]*)\)\.map",
    "landline block edges": r"listOf\(([^)]*)\)\.forEach \{ edge ->",
    "demo-data landlines": r"val demoDataLandlines: List<String> = listOf\((.*?)\n\s*\)",
    "freephone": r'const val FREEPHONE: String = ("[^"]*")',
}
# AcmaFictionNumbers.auE164's body, which au_e164 below restates.
AU_E164_BODY = 'return "+61" + digits.removePrefix("0")'


def au_e164(written: str) -> str:
    """``AcmaFictionNumbers.auE164``, restated: keep the digits, drop one leading trunk 0 if there
    is one (1800 numbers have none), and prefix +61."""
    digits = "".join(character for character in written if character.isdigit())
    return "+61" + (digits[1:] if digits.startswith("0") else digits)


def phones_allow_list() -> set[str]:
    """The E.164 form of every entry of ``AcmaFictionNumbers.entries``, built as that file builds
    it: the mobiles, each landline block at both edges, the demo-data landlines and the
    freephone number. Its ``allowedE164``."""
    if not ALLOW_LIST_FILE.exists():
        pytest.fail(f"{ALLOW_LIST_FILE} is missing: the phone's allow-list has moved")
    source = ALLOW_LIST_FILE.read_text(encoding="utf-8")
    if AU_E164_BODY not in source:
        pytest.fail(f"auE164 in {ALLOW_LIST_FILE.name} has changed: restate it in au_e164 here")
    parts = {}
    for name, pattern in ALLOW_LIST_PARTS.items():
        match = re.search(pattern, source, re.DOTALL)
        if match is None:
            pytest.fail(f"{ALLOW_LIST_FILE.name} changed shape: its {name} part was not found")
        parts[name] = QUOTED.findall(match.group(1))
        if not parts[name]:
            pytest.fail(f"{ALLOW_LIST_FILE.name} changed shape: its {name} part holds no values")
    written = [
        *parts["mobiles"],
        *(
            f"({area}) {block} {edge}"
            for area in parts["landline area codes"]
            for block in parts["landline blocks"]
            for edge in parts["landline block edges"]
        ),
        *parts["demo-data landlines"],
        *parts["freephone"],
    ]
    allowed = {au_e164(number) for number in written}
    malformed = sorted(number for number in allowed if not re.fullmatch(r"\+61\d{9,10}", number))
    if malformed:
        pytest.fail(f"{ALLOW_LIST_FILE.name} was misread: {malformed} are not Australian numbers")
    return allowed


def test_every_expected_number_is_on_the_phones_allow_list(cases):
    """The root CLAUDE.md allows no real phone number anywhere, and the phone's allow-list is the
    one list of fiction numbers both suites may use (AcmaFictionNumbers.kt calls itself "the
    single allow-list"). Read from the phone's file, not copied, so the two cannot drift."""
    allowed = phones_allow_list()
    expected = {case["expected"] for case in cases if case["expected"] is not None}
    assert expected, "no case expects a number, so nothing was compared with the allow-list"
    assert sorted(expected - allowed) == []


# --- Coverage --------------------------------------------------------------------------------


def accepted(cases, predicate):
    return [case for case in cases if case["expected"] and predicate(case)]


def test_the_file_covers_the_forms_c12_names(cases):
    """C-12: "mobile, landline, +61, 0-prefixed, with spaces, and none"."""
    assert accepted(cases, lambda case: case["expected"].startswith("+614")), "a mobile"
    assert accepted(cases, lambda case: case["expected"][3] in "2378"), "a landline"
    assert accepted(cases, lambda case: case["input"].startswith("+61")), "a +61 form"
    assert accepted(cases, lambda case: case["input"].startswith("0")), "a 0-prefixed form"
    assert accepted(cases, lambda case: " " in case["input"].strip()), "a form with spaces"
    inputs = [case["input"] for case in cases if case["expected"] is None]
    assert None in inputs, "none: null"
    assert "" in inputs, "none: empty"
    assert any(value is not None and value and not value.strip() for value in inputs), "blank"


def refusing_rule(raw):
    """Which rule of the policy refuses ``raw``, asked of the library directly, step by step,
    so that the file's coverage of each refusal is checked independently of to_e164."""
    if raw is None or not raw.strip():
        return "blank"
    try:
        number = phonenumbers.parse(raw, PHONE_NUMBER_DEFAULT_REGION)
    except NumberParseException:
        return "unreadable"
    if phonenumbers.is_possible_number_with_reason(number) != ValidationResult.IS_POSSIBLE:
        return "not possible"
    if (
        phonenumbers.is_possible_number_for_type_with_reason(number, PhoneNumberType.FIXED_LINE)
        == ValidationResult.IS_POSSIBLE_LOCAL_ONLY
    ):
        return "local only"
    if number.country_code == 61 and phonenumbers.national_significant_number(number).startswith("0"):
        return "Australian number starting 0"
    return None


def test_every_refused_case_is_refused_by_a_rule_and_every_rule_has_a_case(cases):
    rules = {case["description"]: refusing_rule(case["input"]) for case in cases}
    for case in cases:
        assert (rules[case["description"]] is None) == (case["expected"] is not None), case
    assert {"blank", "not possible", "local only", "Australian number starting 0"} <= set(
        rules.values()
    )
