"""WSGI entry point.

``application`` is Django's WSGI handler inside ``RefuseUnreadableHeaders`` (CallReady S3-2c). Before
Django sees a request, that answers a JSON 400 when its ``Content-Type`` or ``Accept`` header is longer
than ``MAXIMUM_PARSED_HEADER_LENGTH``, cannot be parsed, or holds a parameter that cannot be encoded as
UTF-8, or when its ``Content-Type`` names a charset that is not UTF-8; the class docstring says why
each. Every way this project serves itself goes through this module: ``deploy/compose.yml`` runs
``waitress-serve ... config.wsgi:application``, the runbooks start Waitress with the same target, and
``manage.py runserver`` loads ``settings.WSGI_APPLICATION``, which is ``config.wsgi.application``
(``django.core.servers.basehttp.get_internal_wsgi_application``). The Django test client does not: it
builds its own handler and request (``django.test.client``), so the tests of what this module refuses
call ``application`` directly or through Waitress.
"""

import codecs
import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application
from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.http import parse_header_parameters

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# The longest Content-Type or Accept value parsed, in characters of the WSGI string. Waitress decodes
# a header's bytes as latin-1 (waitress/parser.py), one character for each byte, so this is also the
# value's length in bytes as sent. parse_header_parameters takes time quadratic in the semicolons
# inside a quoted value: on the development machine S3-2c measured a median of 1.2 ms (at most
# 1.4 ms) for a 2,048-character value of that shape, 49 ms at 16,384 and 1.8 s at 102,400. The
# repository's clients send far less: the web app sends "application/json" in both headers and lets
# the browser write a multipart body's Content-Type, and the Django test client's multipart
# Content-Type is 44 characters.
MAXIMUM_PARSED_HEADER_LENGTH = 2048

# The refusals' messages. Each is fixed and repeats nothing the client sent.
CONTENT_TYPE_UNREADABLE_MESSAGE = "The Content-Type header could not be read."
CHARSET_NOT_UTF8_MESSAGE = "The Content-Type header's charset, when one is given, must be utf-8."
ACCEPT_UNREADABLE_MESSAGE = "The Accept header could not be read."
CONTENT_TYPE_TOO_LONG_MESSAGE = f"The Content-Type header is longer than {MAXIMUM_PARSED_HEADER_LENGTH} characters."
ACCEPT_TOO_LONG_MESSAGE = f"The Accept header is longer than {MAXIMUM_PARSED_HEADER_LENGTH} characters."

# What codecs.lookup calls UTF-8, whatever alias names it: "utf-8", "UTF-8", "utf8", "utf_8"...
UTF8_CODEC_NAME = codecs.lookup("utf-8").name


class RefuseUnreadableHeaders:
    """Answer ``400 {"detail": "..."}`` for a request whose ``Content-Type`` or ``Accept`` header this
    project cannot safely read; pass every other request to ``application`` untouched (CallReady
    S3-2c; C-21's item 12 for S3-5).

    **Why here, before Django.** Django builds the request before any middleware runs
    (``WSGIHandler.__call__``), and building it reads ``Content-Type``
    (``HttpRequest._set_content_type_params``): ``parse_header_parameters`` splits it, decoding any
    parameter in RFC 2231's form (``charset*=<encoding>''<percent-encoded text>``) with the encoding
    the client named, and ``codecs.lookup`` is then asked for the charset. Django catches only
    ``LookupError`` from the second. So a charset holding a NUL (``ValueError``), an RFC 2231
    parameter in an encoding Python does not know (``LookupError`` from the first step), and one
    decoding to a lone surrogate (``UnicodeEncodeError``) each left Django's handler altogether, with
    no middleware, no ``handler500`` and no JSON: Waitress answered with its own 500 page. Only a
    WSGI wrapper runs before that.

    **What is refused, with which message.** ``Content-Type`` is checked first (its length, then
    whether it parses into parameters that encode as UTF-8, then its charset), then ``Accept`` (its
    length, then each media type); the first refusal answers.

    - ``Content-Type`` or ``Accept`` longer than ``MAXIMUM_PARSED_HEADER_LENGTH``, refused before it
      is parsed: ``CONTENT_TYPE_TOO_LONG_MESSAGE``, ``ACCEPT_TOO_LONG_MESSAGE``. Benjamin's ruling of
      6 December 2026, on ``security-reviewer``'s measurement that a long value of the worst shape
      kept ``parse_header_parameters`` busy for seconds, for any client and on any path, and that
      Django's own parse of ``Content-Type`` costs the same.
    - ``Content-Type`` that ``parse_header_parameters`` cannot split, or that splits into a parameter
      whose name or value cannot be encoded as UTF-8: ``CONTENT_TYPE_UNREADABLE_MESSAGE``. An RFC 2231
      parameter can decode to a lone surrogate (``boundary*=raw_unicode_escape''%5Cud800``,
      ``boundary*=utf-7''%2B2AA-``). Django's multipart parser then refused the boundary with a
      ``MultiPartParserError`` whose message repeats it, DRF copied that into its 400, and the reply
      could not be encoded: a 500 (``security-reviewer`` on ``POST /api/users/me/picture``; S3-2c's
      run through the Django test client, which does not pass through this check, on all four
      multipart routes).
    - ``Content-Type`` naming a charset that ``codecs.lookup`` does not resolve to UTF-8:
      ``CHARSET_NOT_UTF8_MESSAGE``. That is any other codec (``utf-16``, ``latin-1``,
      ``raw_unicode_escape``...), a name ``codecs.lookup`` refuses, and a name it does not know.
      Benjamin's ruling of 6 December 2026: Django decodes the query string, and a form's or a
      multipart body's text fields, with the charset the request names, so ``raw_unicode_escape``
      turned six ASCII characters into a lone surrogate, which reached a choice field's message and
      the search route's database query, each a 500 (S3-2c). Django ignores a name it does not know
      and reads UTF-8; refusing it as well keeps one rule, "a named charset is UTF-8", and leaves no
      request the server reads in a charset other than the one it says.
    - ``Accept`` holding a media type that ``parse_header_parameters`` cannot split, or one with a
      parameter that cannot be encoded as UTF-8: ``ACCEPT_UNREADABLE_MESSAGE``. DRF's content
      negotiation splits ``Accept`` at commas and parses each media type the same way
      (``rest_framework.negotiation``, ``rest_framework.utils.mediatypes``), and so does Django's
      ``HttpRequest.accepted_types``; ``q*=nonexistent''%41`` raised ``LookupError`` there, a 500 on
      the routes S3-2c tried and, by DRF's code, on every route that negotiates. This checks each
      media type exactly as those split them.

    No ``Content-Type`` at all, and one with no charset, pass; so does an ``Accept`` that parses.
    Django reads the header from ``CONTENT_TYPE`` and DRF falls back to ``HTTP_CONTENT_TYPE``, so
    both are checked; Waitress puts the header in ``CONTENT_TYPE`` alone (``waitress.task``).

    **The reply.** ``400``, a JSON body ``{"detail": <message>}``, ``Content-Type:
    application/json``, the never-cache headers ``config.middleware.NeverCacheApiMiddleware`` gives
    every ``/api/`` reply (``add_never_cache_headers``), ``X-Content-Type-Options: nosniff`` and the
    body's ``Content-Length``, on any path. The body is never read, so nothing here undoes D-124.
    """

    def __init__(self, application):
        self.application = application

    def __call__(self, environ, start_response):
        refusal = refusal_for(environ)
        if refusal is None:
            return self.application(environ, start_response)
        return bad_request(refusal, start_response)


def _encodes_as_utf8(media_type: str, parameters: dict) -> bool:
    """Whether a parsed header's media type and every parameter name and value encode as UTF-8."""
    try:
        media_type.encode("utf-8")
        for name, value in parameters.items():
            name.encode("utf-8")
            value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def refusal_for(environ) -> str | None:
    """The message ``RefuseUnreadableHeaders`` refuses ``environ`` with, or ``None`` to serve it."""
    for key in ("CONTENT_TYPE", "HTTP_CONTENT_TYPE"):
        if key not in environ:
            continue
        if len(environ[key]) > MAXIMUM_PARSED_HEADER_LENGTH:
            return CONTENT_TYPE_TOO_LONG_MESSAGE
        try:
            media_type, parameters = parse_header_parameters(environ[key])
        except (LookupError, ValueError):
            return CONTENT_TYPE_UNREADABLE_MESSAGE
        if not _encodes_as_utf8(media_type, parameters):
            return CONTENT_TYPE_UNREADABLE_MESSAGE
        if "charset" in parameters:
            try:
                codec_name = codecs.lookup(parameters["charset"]).name
            except (LookupError, ValueError):  # UnicodeError is a ValueError
                return CHARSET_NOT_UTF8_MESSAGE
            if codec_name != UTF8_CODEC_NAME:
                return CHARSET_NOT_UTF8_MESSAGE
    if "HTTP_ACCEPT" in environ:
        if len(environ["HTTP_ACCEPT"]) > MAXIMUM_PARSED_HEADER_LENGTH:
            return ACCEPT_TOO_LONG_MESSAGE
        for media_type in environ["HTTP_ACCEPT"].split(","):
            try:
                main_type, parameters = parse_header_parameters(media_type.strip())
            except (LookupError, ValueError):
                return ACCEPT_UNREADABLE_MESSAGE
            if not _encodes_as_utf8(main_type, parameters):
                return ACCEPT_UNREADABLE_MESSAGE
    return None


def bad_request(message: str, start_response):
    """Start and return the 400 ``RefuseUnreadableHeaders`` answers with."""
    response = JsonResponse({"detail": message}, status=400)
    add_never_cache_headers(response)
    response["X-Content-Type-Options"] = "nosniff"
    body = response.content
    response["Content-Length"] = str(len(body))
    start_response("400 Bad Request", list(response.items()))
    return [body]


application = get_wsgi_application()

# CallReady S3-2a (CR-07, C-21): the hosted configuration does not serve on an unsafe value.
# Waitress runs no Django system check, so a server started without the container's entrypoint
# check, such as `python -m waitress`, or any command run with `--entrypoint` set to skip the
# entrypoint, would otherwise serve whatever the environment says. With CALLREADY_HOSTED on, the `hosted` checks run here, and an Error raises
# ImproperlyConfigured: importing this module fails and no application is handed to the server.
# With the flag off, the default in development and in the test suite, nothing more happens.
if settings.CALLREADY_HOSTED:
    from apps.core.checks import refuse_to_serve_an_unsafe_hosted_configuration

    refuse_to_serve_an_unsafe_hosted_configuration()

# CallReady S3-2c: the header check runs before Django builds any request.
application = RefuseUnreadableHeaders(application)
