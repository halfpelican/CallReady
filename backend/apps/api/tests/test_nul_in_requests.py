"""CallReady S3-2c (C-21, "For later tickets", S3-5 item 12): a NUL byte in a query parameter, a path
segment, a JSON string or a header answers no 500; and the header check that closed the only 500s
found (``config/wsgi.py``).

S3-2c's sweep sent a NUL to every route under ``/api/``: in every writable field of every serializer,
all at once (as text, in a list and as a key) from a signed-out client, an Applicant and an
Administrator, and one field at a time (as text and in a list) signed out and as the
Administrator; in every query parameter a
view reads and in a path segment, from all three; and in 21 header values and 6 ``Content-Type``
values, from all three. One kind of request answered 500: a ``Content-Type`` whose charset Django
could not look up.

**Why it was a 500, and why the fix is outside Django.** Django builds the request before any
middleware runs (``WSGIHandler.__call__``), and building it reads ``Content-Type``
(``HttpRequest._set_content_type_params``). That passes the charset to ``codecs.lookup``, which
raises ``ValueError`` for a name holding a NUL, and Django catches only ``LookupError`` there. The
error left Django's handler altogether: no middleware, no ``handler500``, no JSON; Waitress answered
with its own 500 page. A raw NUL byte in a header never reaches Django through Waitress, which
refused it with its own 400 in the run below (``waitress.rfc7230.HEADER_FIELD_RE`` admits no ASCII
control character in a header value but a space or tab between visible ones). But the header's RFC 2231
form, ``charset*=utf-8''utf-8%00``, is plain ASCII: Waitress passed it, ``parse_header_parameters``
percent-decoded it into a NUL, and the same ``ValueError`` followed. The same form in an encoding
Python does not know raised ``LookupError`` one step earlier, and one decoding to a lone surrogate
``UnicodeEncodeError``; neither holds a NUL, and the same check refuses them.

``config.wsgi.RefuseUnreadableHeaders`` now answers each with a JSON 400 before Django builds the
request. By Benjamin's rulings of 6 December 2026 (C-21, "What S3-2c built") it also refuses: a
charset that is not UTF-8; an
``Accept`` media type that cannot be parsed (DRF's content negotiation raised ``LookupError`` on
``q*=nonexistent''%41``, a 500 on every route that negotiates); a parameter of either header that
cannot be encoded as UTF-8 (a multipart ``boundary*`` decoding to a lone surrogate was repeated in
Django's ``MultiPartParserError``, and the reply could not be encoded: ``security-reviewer``, S3-2c);
and either header longer than ``MAXIMUM_PARSED_HEADER_LENGTH``, before it is parsed.

**The Django test client does not pass through ``config/wsgi.py``.** It builds its own handler and
its own request (``django.test.client.ClientHandler``), so it re-raised these errors instead of
showing a server's reply, and still would. These tests send the requests to the application
``config/wsgi.py`` hands Waitress, directly and through the installed Waitress.

**The other three vectors already answered no 500,** each by a mechanism this ticket leaves as it
is, and the last tests hold them, signed out where the route lets a signed-out client reach it and
from both roles: a query parameter passes a serializer (D-65; ``q`` on the search has its own check),
a path segment that is not an id matches no route, and a JSON string passes ``CharField``'s refusal
of a NUL. Each keeps the 400 or 404 the contract names.
"""

import socket
import threading
from io import BytesIO

import pytest
from rest_framework.test import APIClient

from conftest import PASSWORD
from config.wsgi import (
    ACCEPT_TOO_LONG_MESSAGE,
    ACCEPT_UNREADABLE_MESSAGE,
    CHARSET_NOT_UTF8_MESSAGE,
    CONTENT_TYPE_TOO_LONG_MESSAGE,
    CONTENT_TYPE_UNREADABLE_MESSAGE,
    MAXIMUM_PARSED_HEADER_LENGTH,
    RefuseUnreadableHeaders,
)

pytestmark = pytest.mark.django_db

LOGIN = "/api/auth/login"
LOGIN_BODY = b'{"email": "nobody@example.com", "password": "Not-The-Password-1"}'

# Content-Type values Django could not read, with the message each now gets. All but the first are
# plain ASCII on the wire, so a real server passes them on.
UNREADABLE_CONTENT_TYPES = {
    "raw NUL in charset": ("application/json; charset=utf-8\x00", CHARSET_NOT_UTF8_MESSAGE),
    "RFC 2231 charset decoding to a NUL": ("application/json; charset*=utf-8''utf-8%00", CHARSET_NOT_UTF8_MESSAGE),
    "RFC 2231 charset in an encoding Python does not know": (
        "application/json; charset*=nonexistent''%41", CONTENT_TYPE_UNREADABLE_MESSAGE),
    # Refused for the parameter that cannot be encoded as UTF-8, before the charset is looked up.
    "RFC 2231 charset decoding to a lone surrogate": (
        "application/json; charset*=raw_unicode_escape''%5C%75%64%38%30%30", CONTENT_TYPE_UNREADABLE_MESSAGE),
    "RFC 2231 form of another parameter in an encoding Python does not know": (
        "application/json; foo*=nonexistent''%41", CONTENT_TYPE_UNREADABLE_MESSAGE),
}
# Charsets Django read, or ignored, that are not UTF-8: refused since S3-2c.
NOT_UTF8_CHARSETS = ["utf-16", "latin-1", "raw_unicode_escape", "utf-8-sig", "no-such-charset", ""]
# What still passes.
READABLE_CONTENT_TYPES = [None, "", "application/json", "application/json; charset=utf-8",
                          "application/json; charset=UTF-8", "application/json; charset=utf8",
                          'application/json; charset="utf-8"', "application/json; charset*=utf-8''utf-8",
                          "multipart/form-data; boundary=synthetic", "text/plain"]
UNREADABLE_ACCEPTS = ["application/json; q*=nonexistent''%41",
                      "text/html, application/json; q*=base64''QQ%3D%3D",
                      "application/json; x*=utf\x00''%41",
                      "application/json; x*=raw_unicode_escape''%5Cud800"]
READABLE_ACCEPTS = ["*/*", "application/json", "application/json; q=0.9, */*; q=0.1",
                    "application/json; x*=utf-8''a%00b", "application/json; x=a\x00b"]
ROUTES = [("POST", LOGIN), ("GET", "/api/applications"), ("GET", "/"), ("GET", "/api/no-such-route")]


class _Unread(BytesIO):
    """A request body that fails the test if anything reads it."""

    def read(self, *args, **kwargs):
        raise AssertionError("the body was read")

    readline = read


def _environ(method, path, content_type=None, body=b"", accept=None, query="", unread=False):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SCRIPT_NAME": "",
        "QUERY_STRING": query,
        "SERVER_NAME": "testserver",
        "SERVER_PORT": "80",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "HTTP_HOST": "testserver",
        "REMOTE_ADDR": "127.0.0.1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.version": (1, 0),
        "wsgi.url_scheme": "http",
        "wsgi.input": _Unread(body) if unread else BytesIO(body),
        "wsgi.errors": BytesIO(),
        "wsgi.multithread": True,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
    }
    if content_type is not None:
        environ["CONTENT_TYPE"] = content_type
    if accept is not None:
        environ["HTTP_ACCEPT"] = accept
    return environ


def _call(application, environ):
    """Call a WSGI application; return (status line, headers, body)."""
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"], captured["headers"] = status, headers

    chunks = application(environ, start_response)
    try:
        body = b"".join(chunks)
    finally:
        close = getattr(chunks, "close", None)
        if close is not None:
            close()
    return captured["status"], dict(captured["headers"]), body


def _assert_the_400(status, headers, body, message):
    import json

    assert status == "400 Bad Request", status
    assert json.loads(body) == {"detail": message}
    assert headers["Content-Type"] == "application/json"
    assert headers["Content-Length"] == str(len(body))
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "max-age=0, no-cache, no-store, must-revalidate, private"
    assert "Expires" in headers


# --- The check, before Django ----------------------------------------------------------------


@pytest.mark.parametrize("name", UNREADABLE_CONTENT_TYPES)
@pytest.mark.parametrize("method, path", ROUTES)
def test_an_unreadable_content_type_is_the_checks_400_on_every_kind_of_path(name, method, path):
    from config.wsgi import application

    content_type, message = UNREADABLE_CONTENT_TYPES[name]
    status, headers, body = _call(application, _environ(method, path, content_type, LOGIN_BODY, unread=True))

    _assert_the_400(status, headers, body, message)


@pytest.mark.parametrize("charset", NOT_UTF8_CHARSETS)
def test_a_charset_that_is_not_utf8_is_refused(charset):
    from config.wsgi import application

    environ = _environ("POST", LOGIN, f"application/json; charset={charset}", LOGIN_BODY, unread=True)

    _assert_the_400(*_call(application, environ), CHARSET_NOT_UTF8_MESSAGE)


@pytest.mark.parametrize("accept", UNREADABLE_ACCEPTS)
@pytest.mark.parametrize("method, path", ROUTES)
def test_an_unreadable_accept_is_the_checks_400(accept, method, path):
    from config.wsgi import application

    environ = _environ(method, path, "application/json", LOGIN_BODY, accept=accept, unread=True)

    _assert_the_400(*_call(application, environ), ACCEPT_UNREADABLE_MESSAGE)


def test_the_content_type_the_rest_framework_falls_back_to_is_checked_too():
    """DRF reads ``HTTP_CONTENT_TYPE`` when ``CONTENT_TYPE`` is absent."""
    from config.wsgi import application

    environ = _environ("POST", LOGIN, None, LOGIN_BODY, unread=True)
    environ["HTTP_CONTENT_TYPE"] = "application/json; charset=utf-16"

    _assert_the_400(*_call(application, environ), CHARSET_NOT_UTF8_MESSAGE)


@pytest.mark.parametrize("content_type", READABLE_CONTENT_TYPES)
def test_a_readable_utf8_or_charsetless_content_type_passes_untouched(content_type):
    seen = []

    def downstream(environ, start_response):
        seen.append(environ)
        start_response("204 No Content", [])
        return [b""]

    status, _headers, _body = _call(RefuseUnreadableHeaders(downstream),
                                    _environ("POST", LOGIN, content_type, LOGIN_BODY, unread=True))

    assert status == "204 No Content"
    assert len(seen) == 1


@pytest.mark.parametrize("accept", READABLE_ACCEPTS)
def test_a_readable_accept_passes_untouched(accept):
    seen = []

    def downstream(environ, start_response):
        seen.append(environ)
        start_response("204 No Content", [])
        return [b""]

    status, _headers, _body = _call(RefuseUnreadableHeaders(downstream),
                                    _environ("GET", "/api/applications", None, accept=accept, unread=True))

    assert status == "204 No Content"
    assert len(seen) == 1


def test_a_request_that_passes_reaches_django_as_before():
    from django.core.signals import request_finished, request_started
    from django.db import close_old_connections

    from config.wsgi import application

    # Django's handler closes the database connection when a request starts and finishes, which
    # would close the test's own transaction; the Django test client disconnects the same receiver.
    request_started.disconnect(close_old_connections)
    request_finished.disconnect(close_old_connections)
    try:
        status, headers, body = _call(application, _environ("POST", LOGIN, "application/json; charset=utf-8",
                                                            LOGIN_BODY))
    finally:
        request_started.connect(close_old_connections)
        request_finished.connect(close_old_connections)

    assert status.startswith("401 "), status
    assert b"Invalid email or password." in body


SEARCH_WITH_A_SURROGATE = "q=a%5C%75%64%38%30%30b"  # \ud800 as six ASCII characters, percent-encoded


def test_the_search_surrogate_is_refused_before_django():
    """``GET /api/search?q=`` with a charset that decodes six ASCII characters into a lone surrogate
    reached the database query, and psycopg could not encode it: a 500 (S3-2c). The charset is now
    refused before Django builds the request, so the query is never decoded with it. No session is
    sent: the refusal comes before authentication, so a signed-in caller gets the same reply (the
    multipart tests below send one)."""
    from config.wsgi import application

    environ = _environ("GET", "/api/search", "text/plain; charset=raw_unicode_escape", query=SEARCH_WITH_A_SURROGATE)

    _assert_the_400(*_call(application, environ), CHARSET_NOT_UTF8_MESSAGE)


# --- Through the installed Waitress --------------------------------------------------------------


def _serve(application):
    from waitress.server import create_server

    server = create_server(application, host="127.0.0.1", port=0, threads=1)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server, thread


def _stop(server, thread):
    # Closed from inside the loop's own thread, so no socket is closed while select() is waiting on
    # it (the same stop as apps/core/tests/test_hosted_deployment_files.py).
    server.trigger.pull_trigger(server.close)
    thread.join(timeout=10)
    assert not thread.is_alive()


def _exchange(port, request):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as connection:
        connection.sendall(request)
        reply = b""
        while True:
            try:
                data = connection.recv(65536)
            except ConnectionError:
                break
            if not data:
                break
            reply += data
        return reply


def _through_waitress(request_line, headers, body=b""):
    from config.wsgi import application

    server, thread = _serve(application)
    try:
        return _exchange(
            server.effective_port,
            request_line + b"\r\nHost: testserver\r\nConnection: close\r\n" + headers
            + b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body,
        )
    finally:
        _stop(server, thread)


@pytest.mark.parametrize("name", [name for name, (value, _message) in UNREADABLE_CONTENT_TYPES.items()
                                  if "\x00" not in value])
def test_through_waitress_an_ascii_content_type_django_could_not_read_is_the_400(name):
    content_type, message = UNREADABLE_CONTENT_TYPES[name]

    reply = _through_waitress(b"POST " + LOGIN.encode() + b" HTTP/1.1",
                              b"Content-Type: " + content_type.encode("ascii") + b"\r\n", LOGIN_BODY)

    assert reply.startswith(b"HTTP/1.1 400 Bad Request\r\n"), reply[:200]
    assert reply.endswith(('{"detail": "%s"}' % message).encode()), reply[-200:]


def test_through_waitress_an_unreadable_accept_is_the_400():
    reply = _through_waitress(b"GET /api/applications HTTP/1.1", b"Accept: application/json; q*=nonexistent''%41\r\n")

    assert reply.startswith(b"HTTP/1.1 400 Bad Request\r\n"), reply[:200]
    assert reply.endswith(('{"detail": "%s"}' % ACCEPT_UNREADABLE_MESSAGE).encode())


def test_through_waitress_the_search_surrogate_is_the_400():
    reply = _through_waitress(b"GET /api/search?" + SEARCH_WITH_A_SURROGATE.encode() + b" HTTP/1.1",
                              b"Content-Type: text/plain; charset=raw_unicode_escape\r\n")

    assert reply.startswith(b"HTTP/1.1 400 Bad Request\r\n"), reply[:200]
    assert reply.endswith(('{"detail": "%s"}' % CHARSET_NOT_UTF8_MESSAGE).encode())


def test_through_waitress_a_raw_nul_in_a_header_is_waitresss_own_400_before_django():
    """What must not move, and why the raw byte needs no check of ours: Waitress refuses it."""
    calls = []

    def application(environ, start_response):
        calls.append(environ["PATH_INFO"])
        start_response("200 OK", [("Content-Length", "0")])
        return [b""]

    server, thread = _serve(application)
    try:
        replies = [
            _exchange(server.effective_port,
                      b"GET /api/applications HTTP/1.1\r\nHost: testserver\r\nConnection: close\r\n"
                      + header + b"\r\n\r\n")
            for header in (b"Authorization: Bearer ab\x00cd", b"Cookie: csrftoken=ab\x00cd",
                           b"X-CSRFToken: ab\x00cd", b"Content-Type: application/json; charset=utf-8\x00")
        ]
    finally:
        _stop(server, thread)
    # Waitress writes its parser's refusal as HTTP/1.0, since it never read the request's version.
    assert all(reply.startswith(b"HTTP/1.0 400 Bad Request\r\n") for reply in replies), [
        reply[:40] for reply in replies
    ]
    assert calls == []


# --- A parameter that cannot be encoded as UTF-8 (security-reviewer, S3-2c) ---------------------
# A multipart Content-Type whose boundary, in RFC 2231 form, decodes to a lone surrogate. Django's
# multipart parser refused that boundary with a MultiPartParserError repeating it, DRF copied the
# message into its 400, and the renderer could not encode the reply: a 500 on every multipart route,
# signed in. The check now refuses the Content-Type before Django sees it, so the parser never runs.

SURROGATE_BOUNDARIES = {
    "raw_unicode_escape": "multipart/form-data; boundary*=raw_unicode_escape''%5Cud800",
    "unicode_escape": "multipart/form-data; boundary*=unicode_escape''%5Cud800",
    "utf-7": "multipart/form-data; boundary*=utf-7''%2B2AA-",
}
MULTIPART_ROUTES = ["/api/documents", "/api/users/me/picture", "/api/meetings", "/api/transcriptions"]


@pytest.mark.parametrize("url", MULTIPART_ROUTES)
@pytest.mark.parametrize("name", SURROGATE_BOUNDARIES)
def test_a_multipart_boundary_that_is_not_utf8_is_refused_before_the_route(employee_client, url, name):
    from config.wsgi import application

    environ = _environ("POST", url, SURROGATE_BOUNDARIES[name], b"synthetic body", unread=True)
    environ["HTTP_COOKIE"] = f"sessionid={employee_client.cookies['sessionid'].value}"

    _assert_the_400(*_call(application, environ), CONTENT_TYPE_UNREADABLE_MESSAGE)


@pytest.mark.parametrize("url", MULTIPART_ROUTES)
@pytest.mark.parametrize("name", SURROGATE_BOUNDARIES)
def test_through_waitress_a_multipart_boundary_that_is_not_utf8_is_the_400(employee_client, url, name):
    cookie = employee_client.cookies["sessionid"].value
    reply = _through_waitress(
        b"POST " + url.encode() + b" HTTP/1.1",
        b"Content-Type: " + SURROGATE_BOUNDARIES[name].encode("ascii") + b"\r\n"
        + b"Cookie: sessionid=" + cookie.encode("ascii") + b"\r\n",
        b"synthetic body",
    )

    assert reply.startswith(b"HTTP/1.1 400 Bad Request\r\n"), reply[:200]
    assert reply.endswith(('{"detail": "%s"}' % CONTENT_TYPE_UNREADABLE_MESSAGE).encode()), reply[-200:]


def test_through_waitress_an_accept_parameter_that_is_not_utf8_is_the_400():
    reply = _through_waitress(b"GET /api/applications HTTP/1.1",
                              b"Accept: application/json; x*=raw_unicode_escape''%5Cud800\r\n")

    assert reply.startswith(b"HTTP/1.1 400 Bad Request\r\n"), reply[:200]
    assert reply.endswith(('{"detail": "%s"}' % ACCEPT_UNREADABLE_MESSAGE).encode())


# --- The length cap (Benjamin's ruling of 6 December 2026) ------------------------------------------
# parse_header_parameters takes time quadratic in the semicolons inside a quoted value. The shape
# below is the one security-reviewer measured, cut to length: a quoted value of semicolons.


def _worst_shape(prefix, length):
    value = prefix + ";" * (length - len(prefix) - 1) + '"'
    assert len(value) == length
    return value


HEADER_KEYS = {
    "CONTENT_TYPE": ('multipart/form-data; boundary="', CONTENT_TYPE_TOO_LONG_MESSAGE),
    "HTTP_CONTENT_TYPE": ('multipart/form-data; boundary="', CONTENT_TYPE_TOO_LONG_MESSAGE),
    "HTTP_ACCEPT": ('a/b; x="', ACCEPT_TOO_LONG_MESSAGE),
}


def _passing_downstream(seen):
    def downstream(environ, start_response):
        seen.append(environ)
        start_response("204 No Content", [])
        return [b""]

    return downstream


@pytest.mark.parametrize("key", HEADER_KEYS)
def test_a_header_at_the_cap_is_parsed(monkeypatch, key):
    import config.wsgi
    from django.utils.http import parse_header_parameters

    parsed = []

    def recording(value):
        parsed.append(value)
        return parse_header_parameters(value)

    monkeypatch.setattr(config.wsgi, "parse_header_parameters", recording)
    prefix, _message = HEADER_KEYS[key]
    environ = _environ("POST", LOGIN, None, unread=True)
    environ[key] = _worst_shape(prefix, MAXIMUM_PARSED_HEADER_LENGTH)
    seen = []

    status, _headers, _body = _call(RefuseUnreadableHeaders(_passing_downstream(seen)), environ)

    assert status == "204 No Content"
    assert len(seen) == 1
    assert [len(value) for value in parsed] == [MAXIMUM_PARSED_HEADER_LENGTH]


@pytest.mark.parametrize("key", HEADER_KEYS)
def test_a_header_over_the_cap_is_refused_without_being_parsed(monkeypatch, key):
    import config.wsgi

    def never(value):
        raise AssertionError("a header over the cap was parsed")

    monkeypatch.setattr(config.wsgi, "parse_header_parameters", never)
    prefix, message = HEADER_KEYS[key]
    environ = _environ("POST", LOGIN, None, unread=True)
    environ[key] = _worst_shape(prefix, MAXIMUM_PARSED_HEADER_LENGTH + 1)

    _assert_the_400(*_call(config.wsgi.application, environ), message)


def test_the_reviewers_long_accept_is_refused_without_being_parsed(monkeypatch):
    """security-reviewer's request: an Accept of 260,000 semicolons inside quotes, signed out."""
    import config.wsgi

    def never(value):
        raise AssertionError("a header over the cap was parsed")

    monkeypatch.setattr(config.wsgi, "parse_header_parameters", never)
    environ = _environ("GET", "/", None, accept='a/b; x="' + ";" * 260_000 + '"', unread=True)

    _assert_the_400(*_call(config.wsgi.application, environ), ACCEPT_TOO_LONG_MESSAGE)


def test_the_repositorys_own_headers_are_far_below_the_cap():
    from django.test.client import MULTIPART_CONTENT

    for value in ("application/json", MULTIPART_CONTENT, "application/json; charset=utf-8"):
        assert len(value) < MAXIMUM_PARSED_HEADER_LENGTH // 10, value


# --- What must not move: the NUL refusals the contract already names ---------------------------
# The three query routes and the conversation create take a session, so a signed-out client gets
# their 401 and never reaches the parameter; registration takes a JSON string signed out, and a path
# segment is resolved before any authentication.


def test_a_nul_in_a_query_parameter_keeps_the_browse_routes_field_keyed_400(session_client):
    response = session_client.client.get("/api/documents/browse?status=Indexed%00")

    assert response.status_code == 400
    assert response.json() == {"status": ["Not one of the allowed values."]}


def test_a_nul_in_a_query_parameter_keeps_the_dashboards_field_keyed_400(session_client):
    response = session_client.client.get("/api/dashboard?department=ab%00cd")

    assert response.status_code == 400
    assert response.json() == {"department": ["Null characters are not allowed."]}


def test_a_nul_in_a_query_parameter_keeps_the_searchs_own_400(session_client):
    response = session_client.client.get("/api/search?q=ab%00cd")

    assert response.status_code == 400
    assert response.json() == {"q": ["A search term cannot contain a null character."]}


def test_a_nul_in_a_json_string_keeps_charfields_own_refusal(session_client):
    response = session_client.client.post("/api/conversations", {"title": "ab\u0000cd"}, format="json")

    assert response.status_code == 400
    assert response.json() == {"title": ["Null characters are not allowed."]}


def test_a_nul_in_a_json_string_keeps_charfields_own_refusal_signed_out(api_client):
    response = api_client.post("/api/auth/register",
                               {"name": "ab\u0000cd", "email": "synthetic.new@example.com", "password": PASSWORD},
                               format="json")

    assert response.status_code == 400
    assert response.json() == {"name": ["Null characters are not allowed."]}


@pytest.mark.parametrize("role", ["anonymous", "employee", "administrator"])
def test_a_nul_in_a_path_segment_is_the_json_404(request, role):
    client = APIClient()
    if role != "anonymous":
        client.force_login(request.getfixturevalue(role))

    for path in ("/api/applications/ab%00cd", "/api/documents/%00", "/api/%00"):
        response = client.get(path)

        assert response.status_code == 404, path
        assert response.json() == {"detail": "Not found."}, path
