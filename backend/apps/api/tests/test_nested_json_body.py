"""CallReady S3-2c (C-13, the S3-2 and S3-5 row): a JSON body nested too deeply to decode answers 400,
never 500, on every route that reads a JSON body, signed out included.

DRF's ``JSONParser`` catches ``ValueError`` and nothing else. ``json.load`` raises
``RecursionError``, which is not one, when the nesting passes CPython's C recursion limit: 3,000
under ``_WIN32`` and 10,000 on a release build for Linux on x86-64 in Python 3.12's
``Include/cpython/pystate.h``, less what the stack already holds. On the Windows development machine
S3-2c measured 2,932 balanced levels decoded and 2,933 refused on ``POST /api/auth/login``; the limit
on Linux, where CI and the container run, was not measured. The error left the view, and Django
answered ``500 {"detail": "A server error occurred."}`` and logged a traceback, on any route that
reads a JSON body, the five open ones from a client that is not signed in. The platform already
refuses the same input from a model, in ``apps/ai/schema.py::_loads_reply``.

**Bodies deeper than either limit.** ``"[" * 100000``, refused before the closing brackets would be
read, and 100,000 balanced levels of a list (200,000 bytes) and of an object (600,001 bytes), each
inside Django's 2,621,440-byte ``DATA_UPLOAD_MAX_MEMORY_SIZE`` (a test below checks it), so the same
tests hold on Windows and on Linux. Each route is tried from every client that reaches its parser:
signed out on the open routes; both roles on the routes either may write; the Administrator on the
routes behind a code only that role holds.

Since S3-2c the project's ``JSONParser`` (``apps/api/parsers.py``) turns the ``RecursionError`` into
DRF's ``ParseError``: ``400 {"detail": "JSON parse error - nested too deeply to decode."}``, and
nothing reaches the error log.

**Nothing past the parser recurses.** The last tests find, at run time and through the test client,
the deepest nesting the parser accepts on each route, and send a value that deep to each JSON-body
choice field that repeated its input and to the nested fields. Each must answer an ordinary 400
from its field, not the parser's refusal and not a 500. S3-2c checked this by hand at the Windows
limit; on Linux these tests check it at Linux's.
"""

import uuid

import pytest
from django.utils import timezone

from apps.api.parsers import JSON_NESTED_TOO_DEEPLY_MESSAGE
from apps.applications.tests.builders import make_application, make_contact, make_document, make_meeting
from apps.core.constants import ADMINISTRATOR_ROLE_NAME, APPLICANT_ROLE_NAME
from apps.meetings.models import ActionItem
from apps.retrieval.models import KnowledgeGap

pytestmark = pytest.mark.django_db

# Far past CPython's C recursion limit on Windows (3,000) and on Linux (10,000) alike.
DEPTH = 100_000
UNCLOSED = b"[" * DEPTH
BODIES = {
    "unclosed-list": UNCLOSED,
    "balanced-list": b"[" * DEPTH + b"]" * DEPTH,
    "balanced-object": b'{"a":' * DEPTH + b"1" + b"}" * DEPTH,
}
BOTH = [APPLICANT_ROLE_NAME, ADMINISTRATOR_ROLE_NAME]

# The five routes open to a client that is not signed in, each of which reads a JSON body.
OPEN_JSON_ROUTES = [
    "/api/auth/register",
    "/api/auth/login",
    "/api/auth/password-reset",
    "/api/auth/password-reset/confirm",
    "/api/auth/device-token",
]


def _send(client, method, url, body):
    return client.generic(method, url, data=body, content_type="application/json")


def _assert_refused_cleanly(response, error_log_file):
    assert response.status_code == 400, response.status_code
    assert response.json() == {"detail": JSON_NESTED_TOO_DEEPLY_MESSAGE}
    logged = error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""
    assert "RecursionError" not in logged
    assert "Traceback" not in logged


@pytest.mark.parametrize("name", BODIES)
@pytest.mark.parametrize("url", OPEN_JSON_ROUTES)
def test_an_open_route_refuses_a_deeply_nested_body_signed_out(api_client, error_log_file, url, name):
    _assert_refused_cleanly(_send(api_client, "POST", url, BODIES[name]), error_log_file)


def _routes_both_roles_write(user, other_user):
    """(method, url) for routes either role may write, with the rows each needs to reach its parser."""
    document = make_document(other_user, visible_to_roles=BOTH, department="Synthetic Department")
    meeting = make_meeting(visible_to_roles=BOTH)
    item = ActionItem.objects.create(meeting=meeting, description="SYNTHETIC: send the notes.", origin="user",
                                     owner=user)
    application = make_application(user)
    contact = make_contact(application)
    return [
        ("POST", "/api/auth/change-password"),
        ("POST", f"/api/documents/{document.pk}/classification"),
        ("POST", f"/api/documents/{document.pk}/tags"),
        ("POST", f"/api/documents/{document.pk}/proposed-tags/confirm"),
        ("POST", f"/api/documents/{document.pk}/proposed-tags/reject"),
        ("POST", "/api/meetings"),
        ("POST", f"/api/meetings/{meeting.pk}/action-items"),
        ("PATCH", f"/api/meetings/{meeting.pk}/action-items/{item.pk}"),
        ("POST", "/api/ask"),
        ("POST", "/api/conversations"),
        ("POST", "/api/applications"),
        ("PATCH", f"/api/applications/{application.pk}"),
        ("POST", f"/api/applications/{application.pk}/status"),
        ("POST", f"/api/applications/{application.pk}/contacts"),
        ("PATCH", f"/api/applications/{application.pk}/contacts/{contact.pk}"),
        ("POST", f"/api/applications/{application.pk}/documents"),
        ("POST", f"/api/applications/{application.pk}/meetings"),
    ]


def test_every_route_either_role_writes_refuses_a_deeply_nested_body(session_client, error_log_file,
                                                                      employee, administrator):
    other = administrator if session_client.user == employee else employee
    failures = []
    for method, url in _routes_both_roles_write(session_client.user, other):
        for name, body in BODIES.items():
            try:
                response = _send(session_client.client, method, url, body)
            except RecursionError:
                failures.append((method, url, name, "RecursionError"))
                continue
            if (response.status_code, response.json()) != (400, {"detail": JSON_NESTED_TOO_DEEPLY_MESSAGE}):
                failures.append((method, url, name, response.status_code))
    assert not failures, failures
    logged = error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""
    assert "Traceback" not in logged


def test_every_administrator_route_refuses_a_deeply_nested_body(administrator_client, error_log_file,
                                                                 employee):
    now = timezone.now()
    gap = KnowledgeGap.objects.create(subject="synthetic gap", occurrence_count=1, first_seen_at=now,
                                      last_seen_at=now)
    routes = [
        ("PATCH", f"/api/users/{employee.pk}/role"),
        ("POST", "/api/tags"),
        ("POST", "/api/departments"),
        ("PATCH", f"/api/knowledge-gaps/{gap.pk}"),
    ]
    failures = []
    for method, url in routes:
        for name, body in BODIES.items():
            try:
                response = _send(administrator_client, method, url, body)
            except RecursionError:
                failures.append((method, url, name, "RecursionError"))
                continue
            if (response.status_code, response.json()) != (400, {"detail": JSON_NESTED_TOO_DEEPLY_MESSAGE}):
                failures.append((method, url, name, response.status_code))
    assert not failures, failures
    logged = error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""
    assert "Traceback" not in logged


def test_an_applicant_on_an_administrator_route_is_still_refused_before_the_body_is_read(employee_client,
                                                                                         administrator):
    """What must not move: the 403 comes before the parser, so a nested body changes nothing there."""
    response = _send(employee_client, "PATCH", f"/api/users/{administrator.pk}/role", UNCLOSED)

    assert response.status_code == 403


def test_a_signed_out_client_on_a_protected_route_is_still_refused_before_the_body_is_read(api_client):
    response = _send(api_client, "POST", "/api/applications", UNCLOSED)

    assert response.status_code == 401


def test_a_shallow_malformed_body_keeps_drfs_own_parse_error(api_client):
    """What must not move: an ordinary syntax error is DRF's own 400, as before."""
    response = _send(api_client, "POST", "/api/auth/login", b"{not json")

    assert response.status_code == 400
    assert response.json()["detail"].startswith("JSON parse error - ")


def test_an_unknown_id_is_unaffected(employee_client):
    """What must not move: the application edit looks the application up before it reads the body
    (``own_application_or_404``), so an id that names nothing is still its 404."""
    response = _send(employee_client, "PATCH", f"/api/applications/{uuid.uuid4()}", UNCLOSED)

    assert response.status_code == 404


def test_every_body_here_is_inside_djangos_in_memory_limit(settings):
    """Each body is parsed, not refused unread by DATA_UPLOAD_MAX_MEMORY_SIZE (a 400 of its own)."""
    for name, body in BODIES.items():
        assert len(body) < settings.DATA_UPLOAD_MAX_MEMORY_SIZE, name


# --- Nothing past the parser recurses, at whatever limit this platform has ------------------------


# Above CPython's C recursion limit on Windows (3,000) and on Linux (10,000), so the search below
# always starts above the deepest nesting the parser accepts.
SEARCH_CEILING = 20_000


def _nested_under(key, depth):
    return ('{"%s": ' % key).encode() + b"[" * depth + b"]" * depth + b"}"


def _refused_by_the_parser(response):
    return response.status_code == 400 and response.json() == {"detail": JSON_NESTED_TOO_DEEPLY_MESSAGE}


def _deepest_accepted(client, method, url):
    """The deepest balanced list, under a key no serializer reads, that the parser accepts on this
    route, found by bisection through the test client. Rate counters are cleared before each request,
    so a route's own rate never answers in the parser's place."""
    from django.core.cache import cache

    low, high = 1, SEARCH_CEILING
    while low < high:
        middle = (low + high + 1) // 2
        cache.clear()
        if _refused_by_the_parser(_send(client, method, url, _nested_under("zz_unread_key", middle))):
            high = middle - 1
        else:
            low = middle
    return low


@pytest.fixture
def targets(administrator):
    document = make_document(administrator, visible_to_roles=BOTH, department="Synthetic Department")
    now = timezone.now()
    gap = KnowledgeGap.objects.create(subject="synthetic gap", occurrence_count=1, first_seen_at=now,
                                      last_seen_at=now)
    application = make_application(administrator)
    return {"document": document.pk, "gap": gap.pk, "application": application.pk}


# (method, address, field): each JSON-body choice field that repeated its input, the list and nested
# fields, and a boolean and a text field for contrast.
DEEP_VALUE_CASES = [
    ("POST", "/api/documents/{document}/classification", "doc_type"),
    ("POST", "/api/documents/{document}/tags", "dimension"),
    ("POST", "/api/documents/{document}/proposed-tags/confirm", "dimension"),
    ("POST", "/api/documents/{document}/proposed-tags/reject", "dimension"),
    ("POST", "/api/tags", "dimension"),
    ("POST", "/api/meetings", "visible_to_roles"),
    ("POST", "/api/meetings", "attendees"),
    ("PATCH", "/api/knowledge-gaps/{gap}", "status"),
    ("POST", "/api/applications", "status"),
    ("POST", "/api/applications/{application}/contacts", "phone_numbers"),
    ("POST", "/api/applications/{application}/documents", "kind"),
    ("POST", "/api/auth/login", "remember"),
    ("POST", "/api/ask", "question"),
]


@pytest.mark.parametrize("method, address, field", DEEP_VALUE_CASES,
                         ids=[f"{method} {address} {field}" for method, address, field in DEEP_VALUE_CASES])
def test_the_deepest_value_the_parser_accepts_gets_its_fields_ordinary_400(administrator_client, targets,
                                                                          error_log_file, method, address,
                                                                          field):
    from django.core.cache import cache

    url = address.format(**targets)
    deepest = _deepest_accepted(administrator_client, method, url)
    assert 1 < deepest < SEARCH_CEILING, deepest

    cache.clear()
    response = _send(administrator_client, method, url, _nested_under(field, deepest))
    cache.clear()
    one_deeper = _send(administrator_client, method, url, _nested_under(field, deepest + 1))

    assert response.status_code == 400, (deepest, response.status_code)
    assert field in response.json(), (deepest, response.json())
    assert _refused_by_the_parser(one_deeper), (deepest, one_deeper.status_code)
    logged = error_log_file.read_text(encoding="utf-8") if error_log_file.exists() else ""
    assert "Traceback" not in logged
