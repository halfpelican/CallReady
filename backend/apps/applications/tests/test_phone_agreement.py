"""The server's CR-01 and CR-02 values must equal the phone's copies (S2-1, S4-1; C-12).

The phone caches what the server sends and reads it back by exact match. A status, source or
document kind spelled differently here is one the phone does not know. Since S4-1 the phone reads
such a value without failing, but not as the server holds it: a status as no status, so the
application counts as not live (Benjamin's ruling of 8 December 2026), and a source or a document
kind as "other". Nothing reports the change. A different library version could normalise a number
differently, and a contact would then stop matching without any error (C-12, "Phone numbers are
compared as exact text"). Nothing else ties the two trees: the phone's suite cannot import Python,
and this suite's fixtures are written against the server's own values.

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
DOCUMENT_KIND_ENUM = SOURCES / "data" / "local" / "entity" / "DocumentKind.kt"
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


def test_the_sources_are_the_phones_in_the_same_order():
    """Since S4-1 (8 December 2026, C-12) the phone holds the server's five sources, "other"
    included, spelled and ordered as the server stores them. The five are Benjamin's ruling for
    S2-1 (C-13, ruling 2): the four the phone held then, as it spelled them, plus "other".

    An unknown value from a newer server reads as "other" on the phone
    (ApplicationSource.UNKNOWN_READS_AS). That is the phone's behaviour, and the phone's own suite
    tests it (EnumConvertersTest, ApplicationDaoTest): this test reads only the stored values."""
    assert stored_values(SOURCE_ENUM) == constants.APPLICATION_SOURCE_VALUES


def test_the_document_kinds_are_the_phones_in_the_same_order():
    """Since S4-1 (8 December 2026, C-12) the phone holds the server's four document kinds,
    spelled as the server stores them and the sync sends them. The order is held too because it is
    the server's own: the detail route and the sync list an application's linked documents by the
    kind's place in APPLICATION_DOCUMENT_KINDS (application_serializers.KIND_ORDER).

    A kind that is null, empty or not one of the four reads as "other" on the phone
    (DocumentKind.fromStoredValue), as Benjamin ruled (C-12, "Addition, S2-5", "Ruled after the
    reviews"). That is the phone's behaviour, and the phone's own suite tests it
    (EnumConvertersTest, LinkedTitleDaoTest): this test reads only the stored values."""
    assert stored_values(DOCUMENT_KIND_ENUM) == constants.APPLICATION_DOCUMENT_KINDS


def test_the_default_region_is_the_phones():
    match = re.search(r'const val DEFAULT_REGION = "([A-Z]{2})"', read(NORMALISER))
    assert match, "DEFAULT_REGION not found in LibPhoneNumberNormaliser.kt"
    assert match.group(1) == constants.PHONE_NUMBER_DEFAULT_REGION


def test_phonenumbers_is_the_same_release_as_the_phones_libphonenumber():
    """The Python port carries the version number of the libphonenumber release it was built
    from, so equal numbers mean the same metadata and the same rules on both sides."""
    phones = tomllib.loads(read(VERSION_CATALOGUE))["versions"]["libphonenumber"]
    assert phonenumbers.__version__ == phones == "9.0.44"
