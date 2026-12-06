"""The API's two request parsers: DRF's own, each with one failure turned into DRF's 400 (CallReady
S3-2c; C-13, the row for S3-2 and S3-5).

``DEFAULT_PARSER_CLASSES`` names ``JSONParser``, and every view that names a parser itself names one
of these two (``apps/api/tests/test_request_parsers.py`` walks every route and fails on DRF's own
class). Each subclasses DRF's class of the same name, so DRF treats it exactly as its own: a
``JSONParser`` is still read from ``request.body`` (``rest_framework.request.Request._parse`` checks
``isinstance(parser, JSONParser)``), which holds a JSON body to Django's
``DATA_UPLOAD_MAX_MEMORY_SIZE``.
"""

from rest_framework import parsers
from rest_framework.exceptions import ParseError

# The 400 for a JSON body nested past what CPython's C recursion limit lets json decode. Fixed, and
# quoting nothing of the body; DRF's own prefix, so it reads like DRF's other JSON parse errors.
JSON_NESTED_TOO_DEEPLY_MESSAGE = "JSON parse error - nested too deeply to decode."

# The 400 for a multipart part whose header names, in a parameter's RFC 2231 form (``filename*=``,
# ``name*=``), a character encoding Python cannot decode text with. Fixed, and quoting nothing of the
# header; DRF's own prefix for a multipart parse error.
MULTIPART_UNKNOWN_ENCODING_MESSAGE = (
    "Multipart form parse error - a part's header names a character encoding that cannot be used."
)


class JSONParser(parsers.JSONParser):
    """DRF's ``JSONParser``, with a body nested too deeply answered 400 rather than 500.

    DRF's own catches ``ValueError`` and nothing else. ``json.load`` raises ``RecursionError``, which
    is not one, once the nesting passes CPython's C recursion limit. In Python 3.12's
    ``Include/cpython/pystate.h`` that limit is 3,000 under ``_WIN32`` and 10,000 on a release build
    for Linux on x86-64, and what the stack already holds counts against it: on the Windows
    development machine S3-2c measured 2,932 levels decoded and 2,933
    refused on ``POST /api/auth/login``, a body of a few kilobytes. The limit on Linux, where the
    container and CI run, is higher and was not measured. The error left the view and Django answered
    500, on every route that reads a JSON body, the five open ones included. ``apps/ai/schema.py``'s
    ``_loads_reply`` refuses the same input from a model.

    Nothing past the parser recursed, at the Windows limit: S3-2c sent values at the deepest nesting
    the parser accepted to each JSON-body choice field that repeated its input, to the list fields
    and to the nested phone-number serializer, and each answered an ordinary 400.
    ``apps/api/tests/test_nested_json_body.py`` finds the deepest nesting accepted at run time and
    checks the same, so a run on Linux checks it at Linux's limit. So the recursion limit is the bound,
    and no other is set here.
    """

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise ParseError(JSON_NESTED_TOO_DEEPLY_MESSAGE) from None


class MultiPartParser(parsers.MultiPartParser):
    """DRF's ``MultiPartParser``, with a part header that names an unusable encoding answered 400
    rather than 500.

    A part's ``Content-Disposition`` may give a parameter in RFC 2231's form, ``filename*=<encoding>''
    <percent-encoded text>``. Django's multipart parser reads each part header with
    ``parse_header_parameters``, which decodes that text with the encoding the client named
    (``django.utils.http``). An encoding Python does not know, or one that is not a text encoding
    (``base64``, ``rot13``...), raises ``LookupError``. Django skips a header line that raises
    ``ValueError``, which covers the other failures of that decoding (an encoding name holding a NUL,
    one that refuses ``errors="replace"``), but not ``LookupError``, so it left the view and Django
    answered 500 (``POST /api/documents`` with ``filename*=nonexistent''%41``, S3-2c).

    **Only ``LookupError`` itself is caught, never a subclass and never ``Exception``.** The codec
    registry raises ``LookupError`` exactly, for both kinds of unusable name (checked in S3-2c).
    ``KeyError`` and ``IndexError`` are ``LookupError``'s subclasses; one of them raised inside the
    parser would be a fault in the code, and stays the 500 a fault should be, as does every other
    exception. Django's own refusals keep their handling: a body over Django's limits raises
    ``SuspiciousOperation``, which Django answers, and ``MultiPartParserError`` is DRF's 400 already.
    That 400's message can repeat the request's ``Content-Type`` or its boundary. Behind a server
    that serves ``config.wsgi.application`` both encode as UTF-8, because ``config.wsgi`` refuses a
    ``Content-Type`` with a parameter that does not, before Django sees the request; the Django test
    client does not pass through that check.
    """

    def parse(self, stream, media_type=None, parser_context=None):
        try:
            return super().parse(stream, media_type, parser_context)
        except LookupError as error:
            if type(error) is not LookupError:
                raise
            raise ParseError(MULTIPART_UNKNOWN_ENCODING_MESSAGE) from None
