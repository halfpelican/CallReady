"""CallReady S3-2c: the project's two parsers (``apps/api/parsers.py``), and that no view parses with
DRF's own.

**Every view names the project's parsers.** ``DEFAULT_PARSER_CLASSES`` names the project's
``JSONParser`` (``test_configuration.py`` pins the class itself), and five views name their parsers
themselves: the device sign-in (JSON), the meeting create (JSON or multipart), and the document
upload, the profile picture and the transcription segment (multipart). A view that named DRF's own
``JSONParser`` or ``MultiPartParser`` would bring back the 500 each subclass removes, so the walk below
fails on one, over every view the URL conf routes and every view class defined under ``apps/``.

**The multipart parser.** A part's ``Content-Disposition`` may give ``filename*=`` or ``name*=`` in
RFC 2231's form, naming the encoding its text is in. One Python does not know, or that is not a text
encoding, raised ``LookupError`` in Django's multipart parser, which skips a header line that raises
``ValueError`` but not one that raises ``LookupError``, and Django answered 500 (``POST /api/documents`` with ``filename*=nonexistent''%41``,
S3-2c). Each multipart route now answers ``400 {"detail": MULTIPART_UNKNOWN_ENCODING_MESSAGE}``, from
both roles. A well-formed ``filename*=`` is unchanged.

The JSON parser's routes are ``test_nested_json_body.py``'s.
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.test.client import BOUNDARY
from django.urls import get_resolver
from django.urls.resolvers import URLResolver
from rest_framework import parsers as drf_parsers
from rest_framework.exceptions import ParseError
from rest_framework.views import APIView

from apps.api import parsers
from apps.api.parsers import JSON_NESTED_TOO_DEEPLY_MESSAGE, MULTIPART_UNKNOWN_ENCODING_MESSAGE
from conftest import FIXTURE_CORPUS

DRF_OWN = (drf_parsers.JSONParser, drf_parsers.MultiPartParser)


def drf_parsers_named_by(view_class) -> list[str]:
    return [parser.__name__ for parser in getattr(view_class, "parser_classes", ()) if parser in DRF_OWN]


def _routed_view_classes(patterns=None):
    for entry in get_resolver().url_patterns if patterns is None else patterns:
        if isinstance(entry, URLResolver):
            yield from _routed_view_classes(entry.url_patterns)
            continue
        callback = entry.callback
        view_class = getattr(callback, "view_class", None) or getattr(callback, "cls", None)
        if view_class is not None:
            yield view_class


def _defined_view_classes():
    stack = list(APIView.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        if cls.__module__.startswith("apps.") and ".tests" not in cls.__module__:
            yield cls


def test_no_view_parses_with_drfs_own_json_or_multipart_parser():
    views = set(_routed_view_classes()) | set(_defined_view_classes())
    found = {f"{view.__module__}.{view.__qualname__}": drf_parsers_named_by(view) for view in views}

    assert {name: named for name, named in found.items() if named} == {}


def test_the_views_that_name_their_parsers_name_the_projects():
    from apps.api.application_devices import DeviceSignInView
    from apps.api.views import DocumentsView, MeetingsView, OwnPictureView, TranscriptionsView

    assert DeviceSignInView.parser_classes == [parsers.JSONParser]
    assert MeetingsView.parser_classes == [parsers.JSONParser, parsers.MultiPartParser]
    for view in (DocumentsView, OwnPictureView, TranscriptionsView):
        assert view.parser_classes == [parsers.MultiPartParser], view


def test_the_walk_flags_a_view_that_names_drfs_own_parsers():
    class Bare(APIView):
        parser_classes = [drf_parsers.JSONParser, drf_parsers.MultiPartParser, parsers.JSONParser]

    assert drf_parsers_named_by(Bare) == ["JSONParser", "MultiPartParser"]


# --- What each parser turns into a 400, and what it leaves alone -----------------------------------


def _raising(error):
    def parse(self, stream, media_type=None, parser_context=None):
        raise error

    return parse


def test_the_json_parser_turns_a_recursion_error_into_its_400(monkeypatch):
    monkeypatch.setattr(drf_parsers.JSONParser, "parse", _raising(RecursionError("maximum recursion depth")))

    with pytest.raises(ParseError) as raised:
        parsers.JSONParser().parse(None)

    assert raised.value.detail == JSON_NESTED_TOO_DEEPLY_MESSAGE


def test_the_multipart_parser_turns_a_codec_lookup_error_into_its_400(monkeypatch):
    monkeypatch.setattr(drf_parsers.MultiPartParser, "parse", _raising(LookupError("unknown encoding: x")))

    with pytest.raises(ParseError) as raised:
        parsers.MultiPartParser().parse(None)

    assert raised.value.detail == MULTIPART_UNKNOWN_ENCODING_MESSAGE


@pytest.mark.parametrize("error", [KeyError("x"), IndexError("x"), ValueError("x"), RuntimeError("x")])
def test_the_multipart_parser_leaves_every_other_error_as_it_was(monkeypatch, error):
    """``KeyError`` and ``IndexError`` are ``LookupError``'s subclasses; raised in the parser they would
    be faults in the code, and stay the 500 a fault should be, as does every other error."""
    monkeypatch.setattr(drf_parsers.MultiPartParser, "parse", _raising(error))

    with pytest.raises(type(error)):
        parsers.MultiPartParser().parse(None)


# --- The multipart routes -------------------------------------------------------------------------


SAMPLE_TEXT = (FIXTURE_CORPUS / "sample.txt").read_bytes()
MULTIPART = f"multipart/form-data; boundary={BOUNDARY}"


def multipart_body(file_field, disposition_parameters, extra_fields=(), content=SAMPLE_TEXT):
    """A multipart body whose file part's Content-Disposition carries ``disposition_parameters`` as
    written, plus plain text fields."""
    body = (
        f"--{BOUNDARY}\r\nContent-Disposition: form-data; name=\"{file_field}\"; {disposition_parameters}\r\n"
        f"Content-Type: text/plain\r\n\r\n"
    ).encode() + content + b"\r\n"
    for name, value in extra_fields:
        body += f"--{BOUNDARY}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
    return body + f"--{BOUNDARY}--\r\n".encode()


UNKNOWN_ENCODINGS = {
    "filename* in an encoding Python does not know": "filename*=nonexistent''%41.txt",
    "filename* in an encoding that is not a text encoding": "filename*=base64''QQ%3D%3D.txt",
}

MULTIPART_ROUTES = {
    "/api/documents": ("file", [("title", "Synthetic upload")]),
    "/api/users/me/picture": ("picture", []),
    "/api/meetings": ("file", [("title", "Synthetic meeting"), ("meeting_date", "2026-11-25")]),
    "/api/transcriptions": ("audio", []),
}


@pytest.mark.django_db
@pytest.mark.parametrize("parameters", UNKNOWN_ENCODINGS.values(), ids=list(UNKNOWN_ENCODINGS))
@pytest.mark.parametrize("url", MULTIPART_ROUTES)
def test_every_multipart_route_refuses_a_part_header_in_an_unusable_encoding(session_client, url, parameters):
    file_field, extra = MULTIPART_ROUTES[url]
    body = multipart_body(file_field, parameters, extra)

    # Transcription is off in the suite (conftest.py), and the route then refuses before it reads
    # the body; it is switched on here so the parser is reached.
    with override_settings(TRANSCRIPTION_PROVIDER="flm"):
        response = session_client.client.generic("POST", url, data=body, content_type=MULTIPART)

    assert response.status_code == 400, response.content[:200]
    assert response.json() == {"detail": MULTIPART_UNKNOWN_ENCODING_MESSAGE}


@pytest.mark.django_db
def test_a_part_name_in_an_unusable_encoding_is_refused_the_same_way(employee_client):
    body = multipart_body("file", "filename=\"sample.txt\"", [("title", "Synthetic upload")]).replace(
        b'name="title"', b"name*=nonexistent''t%69tle"
    )

    response = employee_client.generic("POST", "/api/documents", data=body, content_type=MULTIPART)

    assert response.status_code == 400
    assert response.json() == {"detail": MULTIPART_UNKNOWN_ENCODING_MESSAGE}


@pytest.mark.django_db
def test_a_well_formed_rfc_2231_filename_still_uploads(session_client):
    """What must not move: ``filename*=utf-8''...`` is read as before, and a NUL percent-encoded in it
    is dropped by Django's own filename cleaning, as S3-2c's probe found it was."""
    for number, parameters in enumerate(("filename*=utf-8''synthetic%20upload.txt",
                                          "filename*=utf-8''synthetic%00upload.txt")):
        # Different bytes each time: the same bytes twice is the upload's 409 for a duplicate.
        content = SAMPLE_TEXT + f"\nSynthetic upload number {number}.\n".encode()
        body = multipart_body("file", parameters, [("title", "Synthetic upload")], content)

        response = session_client.client.generic("POST", "/api/documents", data=body, content_type=MULTIPART)

        assert response.status_code == 201, (parameters, response.content[:200])


@pytest.mark.django_db
def test_an_ordinary_upload_is_unchanged(session_client):
    upload = SimpleUploadedFile("sample.txt", SAMPLE_TEXT, content_type="text/plain")

    response = session_client.client.post("/api/documents", {"file": upload, "title": "Synthetic upload"},
                                          format="multipart")

    assert response.status_code == 201, response.content[:200]
