"""The server's CR-01, CR-02 and CR-06 values must equal the phone's copies (S2-1, S4-1, S4-3; C-12).

The phone caches what the server sends and reads it back by exact match. A status, source or
document kind spelled differently here is one the phone does not know. Since S4-1 the phone reads
such a value without failing, but not as the server holds it: a status as no status, so the
application counts as not live (Benjamin's ruling of 8 December 2026), and a source or a document
kind as "other". Nothing reports the change. A different library version could normalise a number
differently, and a contact would then stop matching without any error (C-12, "Phone numbers are
compared as exact text"). Since S4-3 (CR-06), this file also pins the sync refusal codes
(``SYNC_IN_FLIGHT_CODE``, ``SYNC_BUSY_CODE``) and fallback retry delay
(``SYNC_REFUSED_RETRY_SECONDS``) against ``ApiErrorParser.kt``: a drifted code causes the phone
to misclassify a ``429`` slot refusal, and a drifted default changes its fallback delay. Nothing else
ties the two trees: the phone's suite cannot import Python, and this suite's fixtures are written
against the server's own values.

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
API_ERROR_PARSER = SOURCES / "data" / "remote" / "ApiErrorParser.kt"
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


def _api_error_parser_const(name: str, value_pattern: str, expected_kind: str) -> str:
    matches = re.findall(
        rf"^\s*const val {re.escape(name)}(?::\s*\w+)?\s*=\s*({value_pattern})\s*$",
        read(API_ERROR_PARSER),
        re.MULTILINE,
    )
    assert len(matches) == 1, (
        f"const val {name} ({expected_kind}) not found uniquely in {API_ERROR_PARSER.name}; "
        f"found {len(matches)} match(es)"
    )
    return matches[0]


@pytest.mark.parametrize(
    ("phone_name", "server_name"),
    [
        ("CODE_SYNC_IN_FLIGHT", "SYNC_IN_FLIGHT_CODE"),
        ("CODE_SYNC_BUSY", "SYNC_BUSY_CODE"),
    ],
    ids=["sync_in_flight", "sync_busy"],
)
def test_the_sync_refusal_codes_are_the_phones(phone_name, server_name):
    """CR-06 (S4-3): ``SyncRepository`` distinguishes ``429`` sync slot refusals from the rate
    limit by ``code`` alone (``ApiErrorParser.kt``). A drifted code causes the phone to misclassify
    a slot refusal."""
    raw = _api_error_parser_const(phone_name, r'"(?:[^"\\]|\\.)*"', "single-line string literal")
    phone_value = re.sub(r"\\(.)", r"\1", raw[1:-1])
    server_value = getattr(constants, server_name)
    assert isinstance(server_value, str) and server_value, (
        f"apps/core/constants.py has {server_name} = {server_value!r}, expected a non-empty string"
    )
    assert phone_value == server_value, (
        f"{API_ERROR_PARSER.name} has {phone_name} = {phone_value!r}, and apps/core/constants.py "
        f"has {server_name} = {server_value!r}"
    )


def test_the_sync_default_retry_after_is_the_phones():
    """CR-06 (S4-3): when a ``429`` response has no positive ``Retry-After`` header, the phone
    falls back to ``DEFAULT_SYNC_RETRY_AFTER_SECONDS`` in ``ApiErrorParser.kt``, matching the
    server's ``SYNC_REFUSED_RETRY_SECONDS``."""
    raw = _api_error_parser_const(
        "DEFAULT_SYNC_RETRY_AFTER_SECONDS",
        r"\d+(?:_\d+)*[Ll]?",
        "single-line integer/Long literal",
    )
    phone_value = int(raw.rstrip("Ll").replace("_", ""))
    server_value = constants.SYNC_REFUSED_RETRY_SECONDS
    assert type(server_value) is int and server_value > 0, (
        f"apps/core/constants.py has SYNC_REFUSED_RETRY_SECONDS = {server_value!r}, expected a positive int"
    )
    assert phone_value == server_value, (
        f"{API_ERROR_PARSER.name} has DEFAULT_SYNC_RETRY_AFTER_SECONDS = {phone_value}, and "
        f"apps/core/constants.py has SYNC_REFUSED_RETRY_SECONDS = {server_value}"
    )
