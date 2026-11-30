"""The server's CR-01 values must equal the phone's copies (S2-1; C-12).

The phone caches what the server sends and reads it back by exact match. A status or source
spelled differently here is a row the phone cannot read, and what it does with one is still open
for S4-1 (C-12, "Still open"). A different library version could normalise a number differently,
and a contact would then stop matching without any error (C-12, "Phone numbers are compared as
exact text"). Nothing else ties the two trees: the phone's suite cannot import Python, and this
suite's fixtures are written against the server's own values.

This reads the phone's Kotlin and Gradle files as text and runs nothing from them, as
apps/api/tests/test_front_end_constants_agreement.py reads the front end's. It never edits them.
"""

import re
import tomllib
from pathlib import Path

import phonenumbers
import pytest
from django.conf import settings

from apps.core import constants

ANDROID = Path(settings.BASE_DIR).parent / "android"
SOURCES = ANDROID / "app" / "src" / "main" / "java" / "au" / "com" / "callready"
STATUS_ENUM = SOURCES / "data" / "local" / "entity" / "ApplicationStatus.kt"
SOURCE_ENUM = SOURCES / "data" / "local" / "entity" / "ApplicationSource.kt"
NORMALISER = SOURCES / "data" / "phone" / "LibPhoneNumberNormaliser.kt"
VERSION_CATALOGUE = ANDROID / "gradle" / "libs.versions.toml"

# `    DRAFT("Draft"),`: one entry of an enum whose constructor takes the stored value.
ENUM_ENTRY = re.compile(r'^\s+[A-Z][A-Z0-9_]*\("([^"]*)"\),\s*$', re.MULTILINE)


def read(path: Path) -> str:
    if not path.exists():
        pytest.fail(f"{path} is missing: the phone's copy this test compares with has moved")
    return path.read_text(encoding="utf-8")


def stored_values(path: Path) -> tuple[str, ...]:
    values = tuple(ENUM_ENTRY.findall(read(path)))
    assert values, f"no enum entries found in {path}"
    return values


def test_the_statuses_are_the_phones_in_the_same_order():
    assert stored_values(STATUS_ENUM) == constants.APPLICATION_STATUS_VALUES


def test_the_live_statuses_are_the_phones():
    match = re.search(r'LIVE_SQL_LIST: String = "\(([^"]*)\)"', read(STATUS_ENUM))
    assert match, "LIVE_SQL_LIST not found in ApplicationStatus.kt"
    phones = tuple(value.strip().strip("'") for value in match.group(1).split(","))
    assert phones == constants.LIVE_APPLICATION_STATUSES


def test_the_sources_are_the_phones_four_then_other():
    """Benjamin's ruling for S2-1: the phone's four, spelled as it stores them, plus "other",
    which the phone does not hold yet. S4-1 decides what the phone does with it (C-12)."""
    phones = stored_values(SOURCE_ENUM)
    assert phones == ("Seek", "LinkedIn", "direct", "uni")
    assert constants.APPLICATION_SOURCE_VALUES == (*phones, constants.APPLICATION_SOURCE_OTHER)


def test_the_default_region_is_the_phones():
    match = re.search(r'const val DEFAULT_REGION = "([A-Z]{2})"', read(NORMALISER))
    assert match, "DEFAULT_REGION not found in LibPhoneNumberNormaliser.kt"
    assert match.group(1) == constants.PHONE_NUMBER_DEFAULT_REGION


def test_phonenumbers_is_the_same_release_as_the_phones_libphonenumber():
    """The Python port carries the version number of the libphonenumber release it was built
    from, so equal numbers mean the same metadata and the same rules on both sides."""
    phones = tomllib.loads(read(VERSION_CATALOGUE))["versions"]["libphonenumber"]
    assert phonenumbers.__version__ == phones == "9.0.44"
