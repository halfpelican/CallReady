"""CallReady S3-2c (C-13, the S3-2 and S3-5 row): an OPTIONS request answers 405 and discloses no
docstring, on every route under ``/api/``, and ``Allow`` never lists OPTIONS (Benjamin's ruling 1 of
6 December 2026).

Until S3-2c a caller who passed a route's authentication, permission and throttle checks got DRF's
default metadata for OPTIONS: ``200`` and a body naming the view and giving its class docstring as
``description``, empty where the class has none (``rest_framework.metadata.SimpleMetadata``; the
final security review's finding 15, recorded as D-130 I2). S3-2c's run found 120 such replies across
the routes and the three clients below, 8 of them with an empty description (the register, logout,
``auth/me`` and role-change views have no class docstring). The open routes gave it to anyone. A
caller refused first got the 401 or 403, and ``/api/sync`` already answered 405. Now
``DEFAULT_METADATA_CLASS`` is ``None``, so ``APIView.options()`` answers 405 once those checks pass
(``rest_framework/views.py``), and ``config.middleware.AllowWithoutOptionsMiddleware`` takes OPTIONS
out of the ``Allow`` header DRF sets on every reply.

DRF runs authentication, permissions and throttles before it picks the handler, for every method.
So, from a signed-out client, an Applicant and an Administrator on every route:

- signed out: the 401 on a protected route; the 405 on an open route;
- an Applicant: the 403 on a route whose permission code the Applicant role does not hold; the 405
  everywhere else;
- an Administrator, whose role holds every code: the 405 everywhere;
- every 405 is DRF's own ``{"detail": "Method \\"OPTIONS\\" not allowed."}``, no reply carries DRF's
  metadata keys, and every reply's ``Allow`` names the route's own methods and not OPTIONS.

The routes that take a device token and no session (``TOKEN_ROUTES``) are sent the role's token,
not its session. ``/api/sync`` already answered 405 with ``Allow: GET``
(``http_method_names = ["get"]``).

The dual-role matrix ignores OPTIONS (``dual_role_matrix._IGNORED_METHODS``), so these requests add
no row to it and credit none.

Outside ``/api/`` nothing moves: the single-page app's catch-all (405, ``Allow: GET, HEAD``, no body),
an unmatched ``/api/`` path (the JSON 404, no ``Allow``) and a built file WhiteNoise serves (405,
``Allow: GET, HEAD``).
"""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.api.permissions import HasRolePermission, role_holds
from apps.api.tests.cr06_routes import TOKEN_ROUTES, make_token, token_client
from apps.api.tests.dual_role_matrix import enumerate_endpoints
from config.middleware import without_options

pytestmark = pytest.mark.django_db

METADATA_KEYS = {"name", "description", "renders", "parses", "actions"}
OPTIONS_NOT_ALLOWED = {"detail": 'Method "OPTIONS" not allowed.'}
TOKEN_ROUTE_NAMES = {name for name, _method in TOKEN_ROUTES}


def _routes():
    """Each route under /api/ once, whatever its methods."""
    seen = {}
    for endpoint in enumerate_endpoints():
        seen.setdefault(endpoint.name, endpoint)
    return sorted(seen.values(), key=lambda endpoint: endpoint.name)


ROUTES = _routes()
ROLES = ("anonymous", "employee", "administrator")


def _view_class(endpoint):
    from django.urls import resolve

    match = resolve(reverse(endpoint.name, kwargs=endpoint.reverse_kwargs))
    return getattr(match.func, "view_class", None) or match.func.cls


def _real_methods(endpoint):
    """The methods the route's view serves, as DRF lists them, without OPTIONS: its handlers in the
    order of ``http_method_names``, with HEAD wherever there is a GET (Django's ``View.setup``)."""
    view_class = _view_class(endpoint)
    names = []
    for name in view_class.http_method_names:
        if name == "options":
            continue
        if hasattr(view_class, name) or (name == "head" and hasattr(view_class, "get")):
            names.append(name.upper())
    return ", ".join(names)


def _client(request, role, route_name):
    if role == "anonymous":
        return APIClient(), None
    user = request.getfixturevalue(role)
    if route_name in TOKEN_ROUTE_NAMES:
        _device, token = make_token(user)
        return token_client(token), user
    client = APIClient()
    client.force_login(user)
    return client, user


def _expected_status(endpoint, user):
    if user is None:
        return 401 if endpoint.protected else 405
    codes = [
        permission.permission_name
        for permission in endpoint.permission_classes
        if isinstance(permission, type) and issubclass(permission, HasRolePermission)
    ]
    if any(not role_holds(user.role_id, code) for code in codes):
        return 403
    return 405


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("endpoint", ROUTES, ids=[endpoint.name for endpoint in ROUTES])
def test_options_answers_405_and_discloses_no_docstring(request, endpoint, role):
    client, user = _client(request, role, endpoint.name)
    url = reverse(endpoint.name, kwargs=endpoint.reverse_kwargs)

    response = client.options(url)

    body = response.json()
    assert not (METADATA_KEYS & set(body)), body
    assert response.status_code == _expected_status(endpoint, user), (response.status_code, body)
    if response.status_code == 405:
        assert body == OPTIONS_NOT_ALLOWED
    assert response["Allow"] == _real_methods(endpoint), response["Allow"]


def test_drf_is_set_to_give_no_metadata():
    from rest_framework.settings import api_settings

    assert api_settings.DEFAULT_METADATA_CLASS is None
    assert APIView.metadata_class is None


def test_an_ordinary_reply_lists_the_real_methods_and_not_options(api_client, session_client):
    lockout_policy = api_client.get("/api/auth/lockout-policy")
    applications = session_client.client.get("/api/applications")
    refused = api_client.get("/api/applications")
    wrong_method = api_client.delete("/api/auth/lockout-policy")

    assert (lockout_policy.status_code, lockout_policy["Allow"]) == (200, "GET, HEAD")
    assert (applications.status_code, applications["Allow"]) == (200, "GET, POST, HEAD")
    assert (refused.status_code, refused["Allow"]) == (401, "GET, POST, HEAD")
    assert (wrong_method.status_code, wrong_method["Allow"]) == (405, "GET, HEAD")


def test_the_sync_keeps_its_own_allow(employee):
    _device, token = make_token(employee)

    response = token_client(token).options("/api/sync")

    assert (response.status_code, response["Allow"]) == (405, "GET")


@pytest.mark.parametrize("allow, expected", [
    ("POST, OPTIONS", "POST"),
    ("GET, HEAD, OPTIONS", "GET, HEAD"),
    ("GET, POST, HEAD, OPTIONS", "GET, POST, HEAD"),
    ("options, GET", "GET"),
    ("GET", "GET"),
    ("GET, HEAD", "GET, HEAD"),
])
def test_without_options_removes_only_options_and_keeps_the_order(allow, expected):
    assert without_options(allow) == expected


def test_the_single_page_apps_catch_all_still_answers_options_with_its_own_405(api_client):
    response = api_client.options("/documents/some-client-route")

    assert response.status_code == 405
    assert response["Allow"] == "GET, HEAD"
    assert response.content == b""


def test_an_unmatched_api_path_still_answers_options_with_the_json_404(api_client):
    response = api_client.options("/api/no-such-route")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found."}
    assert "Allow" not in response


def test_a_built_file_still_answers_options_with_whitenoises_own_405(api_client, tmp_path, settings):
    """With a build, WhiteNoise answers a file's path itself and refuses every method but GET and HEAD
    (``whitenoise.responders.NOT_ALLOWED_RESPONSE``); outside /api/, so its Allow stays as it is."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_bytes(b"<!doctype html><title>Synthetic</title>")
    (dist / "assets" / "index-synthetic.js").write_bytes(b"console.log('synthetic')")
    (dist / "favicon.svg").write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    settings.SPA_DIST_DIR = dist
    settings.WHITENOISE_ROOT = dist

    for path in ("/assets/index-synthetic.js", "/favicon.svg"):
        response = api_client.options(path)

        assert response.status_code == 405, path
        assert response["Allow"] == "GET, HEAD", path
