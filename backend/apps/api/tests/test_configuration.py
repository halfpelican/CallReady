"""The settings and wiring every Stage 2 endpoint relies on.

CLAUDE.md section 6 invariant 4 (401 without a session), docs/decisions.md D-21
(session-cookie authentication, IsAuthenticated by default) and FR-01's bcrypt.
"""

import pytest
from django.conf import settings
from django.contrib.auth.hashers import get_hasher, make_password
from django.urls import reverse

from apps.api.tests.cr06_routes import TOKEN_ROUTES
from apps.core.constants import PASSWORD_MINIMUM_LENGTH
from conftest import PASSWORD

pytestmark = pytest.mark.django_db


# --- Global DRF defaults (D-21) ----------------------------------------------------------


def test_every_route_is_protected_unless_it_opts_out():
    assert settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]


def test_authentication_is_the_session_cookie():
    assert settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] == [
        "apps.api.authentication.SessionAuthentication"
    ]


def test_the_api_renders_json_only():
    assert settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] == [
        "rest_framework.renderers.JSONRenderer"
    ]


def test_there_is_no_browsable_api(employee_client):
    # A client that accepts only HTML is refused, in JSON: nothing renders HTML.
    response = employee_client.get(reverse("api-root"), HTTP_ACCEPT="text/html")
    assert response.status_code == 406
    assert response["Content-Type"].startswith("application/json")


# --- The API root: 401 anonymously, reachable from either role ----------------------------


def test_api_root_is_401_anonymously(api_client):
    response = api_client.get(reverse("api-root"))
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Session"
    assert response.json() == {"detail": "Authentication credentials were not provided."}


def test_api_root_is_reachable_from_a_session(session_client):
    assert session_client.client.get(reverse("api-root")).status_code == 200


# --- Password hashing (FR-01) --------------------------------------------------------------


def test_bcrypt_is_the_hasher_for_new_passwords():
    assert settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.BCryptSHA256PasswordHasher"
    assert get_hasher().algorithm == "bcrypt_sha256"
    assert make_password(PASSWORD).startswith("bcrypt_sha256$")


def test_the_password_validators_are_djangos_four_plus_fr_01_complexity():
    # D-25: FR-01 states "min 8 chars, 1 uppercase, 1 number, 1 special character",
    # and none of Django's defaults check a character class.
    names = [validator["NAME"].rsplit(".", 1)[1] for validator in settings.AUTH_PASSWORD_VALIDATORS]
    assert names == [
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
        "ComplexityValidator",
    ]
    assert settings.AUTH_PASSWORD_VALIDATORS[0]["OPTIONS"] == {"user_attributes": ["name", "email"]}


def test_the_minimum_length_is_stated_once():
    """MinimumLengthValidator and ComplexityValidator both check the length, so they
    read the same constant; a literal in either would let them disagree."""
    minimum_length = settings.AUTH_PASSWORD_VALIDATORS[1]["OPTIONS"]["min_length"]
    assert minimum_length == PASSWORD_MINIMUM_LENGTH == 8

    from apps.accounts.validators import ComplexityValidator

    assert ComplexityValidator().minimum_length == PASSWORD_MINIMUM_LENGTH


# --- Cookie flags (D-21) ---------------------------------------------------------------------


def test_session_cookie_is_http_only_and_same_site():
    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_SAMESITE == "Lax"


def test_csrf_cookie_is_readable_by_the_front_end():
    assert settings.CSRF_COOKIE_HTTPONLY is False
    assert settings.CSRF_COOKIE_SAMESITE == "Lax"


def test_the_api_parses_json_only():
    """docs/api-contract.md says JSON bodies. The form parsers are also the login
    CSRF vector (security review, Stage 2 item 7): DRF never checks CSRF on an
    anonymous request, so an HTML form from another origin could post credentials.

    Pinned to the class itself since CallReady S3-2c, not to its name: the project's JSONParser
    (apps/api/parsers.py) shares its name with DRF's own, which would pass a name-only pin."""
    from rest_framework.settings import api_settings

    from apps.api.parsers import JSONParser

    assert api_settings.DEFAULT_PARSER_CLASSES == [JSONParser]


# --- The anonymous endpoints are rate limited (D-26) -------------------------------------------


def _set_auth_rate(monkeypatch, rate):
    """DRF binds THROTTLE_RATES to a class attribute at import, so overriding the
    setting has no effect on an already-imported throttle. Patch the attribute."""
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, "auth": rate}
    )


@pytest.mark.django_db
def test_login_is_rate_limited_per_client(api_client, monkeypatch):
    """With FR-02's lockout enforced, an unthrottled login is a denial-of-service
    primitive: five requests lock any account, and registration's mandatory 409
    identifies which addresses exist. Nothing in the product releases a lock, so
    every account could be held locked indefinitely by anyone."""
    from django.core.cache import cache
    from django.urls import reverse

    _set_auth_rate(monkeypatch, "3/min")
    cache.clear()
    url = reverse("auth-login")
    body = {"email": "nobody@example.com", "password": "Wrong-Password-1!"}

    statuses = [api_client.post(url, body, format="json").status_code for _ in range(4)]

    assert statuses[:3] == [401, 401, 401]
    assert statuses[3] == 429


@pytest.mark.django_db
def test_registration_is_rate_limited_per_client(api_client, monkeypatch):
    """The same throttle scope covers the address oracle that feeds the attack."""
    from django.core.cache import cache
    from django.urls import reverse

    _set_auth_rate(monkeypatch, "2/min")
    cache.clear()
    url = reverse("auth-register")

    statuses = [
        api_client.post(
            url,
            {"name": "A Person", "email": f"person{index}@example.com", "password": "Str0ng-Pass!"},
            format="json",
        ).status_code
        for index in range(3)
    ]

    assert statuses[:2] == [201, 201]
    assert statuses[2] == 429


# Every throttled (route, method) and the scope it is counted in: D-26's two anonymous routes and
# D-79's five per-user ones, as docs/api-contract.md's Stage 5 item 5 table lists them, and FR-10's
# classify in the ingestion scope (D-105). Since D-139 one classify is up to
# MAXIMUM_SUMMARY_SECTIONS + 1 provider requests, and since D-139's further choices (21 November
# 2026) it also holds the ingestion slot, as a reprocess does (apps/api/ingestion_slot.py).
# Every other route and method is unthrottled, the GET beside each throttled POST included, FR-10's
# tag confirm, tag removal and proposed-tag routes too (no provider call, and no Tag made but from a
# proposal the classifier made), and a signed-in user browsing the repository is never rate
# limited. FR-19's three knowledge-gap routes are unthrottled as well: D-107 settles no rate for
# them, they are Administrator-only, and two cycles never run at once (gaps.py's lock).
# Keyword search is throttled in a scope of its own since D-79's note of 10 November 2026: it
# bounds how fast one user can fill SearchLog, which FR-19's cycle reads. A person applying a tag
# is too, since D-79's note on tagging of the same night: each new Topic name typed there becomes a
# permanent Tag (D-105's security review, finding 4). So is an Administrator adding a value, in the
# same "tagging" scope, its POST only (D-128): GET /api/tags stays unthrottled.
THROTTLED_ROUTES = {
    ("auth-register", "POST"): "auth",
    ("auth-login", "POST"): "auth",
    # D-137: the password reset's two routes, on login's and registration's per-address budget.
    ("auth-password-reset", "POST"): "auth",
    ("auth-password-reset-confirm", "POST"): "auth",
    ("ask", "POST"): "ask",
    ("document-list", "POST"): "ingestion",
    ("meeting-list", "POST"): "ingestion",
    ("document-reprocess", "POST"): "ingestion",
    ("document-classify", "POST"): "ingestion",
    ("conversation-list", "POST"): "conversation_create",
    ("search", "GET"): "search",
    # D-138: the knowledge map's two views, one budget (the security review's S3).
    ("knowledge-map", "GET"): "knowledge_map",
    ("knowledge-map-evidence", "GET"): "knowledge_map",
    ("document-tags", "POST"): "tagging",
    ("tag-list", "POST"): "tagging",  # D-128: an Administrator adds a value
    ("department-list", "POST"): "tagging",  # D-129: an Administrator adds a department
    # D-123: one recording segment per request, and the status, which asks FLM each time, in the
    # same budget.
    ("transcription-list", "POST"): "transcription",
    ("transcription-status", "GET"): "transcription",
    # FR-16 (D-125): Generate or Regenerate Summary is one provider call, so it shares the ingestion
    # budget, which FR-10's classify spends too. Its GET is not throttled, because the page polls
    # it while a run is in flight.
    ("meeting-summary", "POST"): "ingestion",
    # The action-item writes, in a budget of their own: the security review of 12 November found
    # one account could add rows without end, and every reader of the meeting loads them all
    # (D-125's third note).
    ("meeting-action-items", "POST"): "action_items",
    ("meeting-action-item", "PATCH"): "action_items",
    ("meeting-action-item", "DELETE"): "action_items",
    # D-137: a password change, in a budget of its own, which is the only bound on guessing the
    # current password from a session left open.
    ("auth-change-password", "POST"): "password_change",
    # D-137: a profile picture uploaded, which Pillow decodes and re-encodes. Its POST only: the
    # DELETE beside it and GET /api/users/{id}/picture are not throttled.
    ("user-own-picture", "POST"): "picture",
    # CallReady, CR-01 (S2-2): every write to an application, its status and its contacts, in one
    # budget of its own, as FR-16's action-item writes share theirs. The two GETs are not
    # throttled. docs/api-contract.md, "CallReady — CR-01 applications".
    ("application-list", "POST"): "applications",
    ("application-detail", "PATCH"): "applications",
    ("application-detail", "DELETE"): "applications",
    ("application-status", "POST"): "applications",
    ("application-contacts", "POST"): "applications",
    ("application-contact", "PATCH"): "applications",
    ("application-contact", "DELETE"): "applications",
    # CallReady, CR-02 (S2-3): linking and unlinking documents and meetings, in the same budget.
    # docs/api-contract.md, "CallReady — CR-02 snapshot".
    ("application-documents", "POST"): "applications",
    ("application-document", "DELETE"): "applications",
    ("application-meetings", "POST"): "applications",
    ("application-meeting", "DELETE"): "applications",
    # CallReady, CR-06 (S2-4; C-02): the device sign-in on login's per-address budget, since it
    # shares login's lockout (ruling 1), and the web app's revoke of one device in a budget of its
    # own. The phone's self-revoke and the device list are not throttled. docs/api-contract.md,
    # "CallReady — CR-06 device tokens".
    ("auth-device-token", "POST"): "auth",
    ("device-detail", "DELETE"): "devices",
    # CallReady, CR-06 (S2-5; C-12): the phone's sync, one unpaged reply of every application, in a
    # budget of its own per user. docs/api-contract.md, "CallReady — CR-06 sync".
    ("sync", "GET"): "sync",
}


def test_exactly_the_documented_routes_are_throttled():
    """Walks every (route, method) under /api/ (the dual-role matrix's enumeration) and asks each
    view, as DRF would on that request, which throttles apply. A route added later with a throttle
    the contract does not list, or a GET throttled with its POST, fails here."""
    from django.urls import resolve, reverse
    from rest_framework.test import APIRequestFactory
    from rest_framework.throttling import ScopedRateThrottle

    from apps.api.tests.dual_role_matrix import enumerate_endpoints

    factory = APIRequestFactory()
    throttled = {}
    for endpoint in enumerate_endpoints():
        url = reverse(endpoint.name, kwargs=endpoint.reverse_kwargs)
        view = resolve(url).func.view_class()
        view.request = factory.generic(endpoint.method, url)
        throttles = view.get_throttles()
        if throttles:
            assert [type(throttle) for throttle in throttles] == [ScopedRateThrottle], endpoint
            throttled[(endpoint.name, endpoint.method)] = view.throttle_scope

    assert throttled == THROTTLED_ROUTES


# --- CallReady, C-02 ruling 2: a device token opens only the routes that opt in -----------------
# The design review's first constraint (the repository root's
# docs/decisions/2026-11-29-C-02-device-token-sign-in.md, "Addition, S2-4"): ruling 2 is enforced by
# tests, not by convention. test_authentication_is_the_session_cookie, above, keeps the token out
# of the defaults. The tests below read every route's own authenticators and compare the routes
# that accept a token with TOKEN_ROUTES; present a valid token, with no cookie, to every other
# protected route; and present a session to each token route.

# TOKEN_ROUTES, the routes that accept a device token, is written by hand in
# apps/api/tests/cr06_routes.py, so that a ticket adds a route to it on purpose (S2-5 added sync; S6-4
# adds the after-call note); test_rbac.py reads the same list.


def _built_views():
    """Every (route, method) under /api/ with its view built as DRF builds it for that request, as
    test_exactly_the_documented_routes_are_throttled builds it."""
    from django.urls import resolve, reverse
    from rest_framework.test import APIRequestFactory

    from apps.api.tests.dual_role_matrix import enumerate_endpoints

    factory = APIRequestFactory()
    for endpoint in enumerate_endpoints():
        url = reverse(endpoint.name, kwargs=endpoint.reverse_kwargs)
        view = resolve(url).func.view_class()
        view.request = factory.generic(endpoint.method, url)
        yield endpoint, [type(authenticator) for authenticator in view.get_authenticators()]


def accepts_a_token(authenticators) -> bool:
    """Whether any of a view's authenticator classes is the device token's, or a subclass of it: a
    subclass on another route would accept the same tokens."""
    from apps.applications.device_tokens import DeviceTokenAuthentication

    return any(issubclass(authenticator, DeviceTokenAuthentication) for authenticator in authenticators)


def accepts_a_session(authenticators) -> bool:
    """Whether any is DRF's session authentication, the platform's own subclass of it included."""
    from rest_framework.authentication import SessionAuthentication

    return any(issubclass(authenticator, SessionAuthentication) for authenticator in authenticators)


def test_exactly_the_listed_routes_accept_a_device_token():
    accepting = {
        (endpoint.name, endpoint.method)
        for endpoint, authenticators in _built_views()
        if accepts_a_token(authenticators)
    }
    assert accepting == TOKEN_ROUTES


def test_a_token_route_accepts_a_token_and_nothing_else_and_no_route_accepts_both():
    """A listed route names exactly the token's authenticator, the class itself, so a subclass put
    there is a change this test makes someone look at. No route accepts both a token and a session."""
    from apps.applications.device_tokens import DeviceTokenAuthentication

    for endpoint, authenticators in _built_views():
        if (endpoint.name, endpoint.method) in TOKEN_ROUTES:
            assert authenticators == [DeviceTokenAuthentication], endpoint
            assert not accepts_a_session(authenticators), endpoint
        else:
            assert not accepts_a_token(authenticators), endpoint
        assert not (accepts_a_token(authenticators) and accepts_a_session(authenticators)), endpoint


def test_the_checks_see_a_subclass_of_either_authenticator():
    """The negative control for the two tests above: a throwaway view naming a subclass of the token's
    authenticator is seen as accepting a token, and one naming a subclass of the session's as
    accepting a session, as the platform's own SessionAuthentication is."""
    from rest_framework.views import APIView

    from apps.api.authentication import SessionAuthentication as PlatformSessionAuthentication
    from apps.applications.device_tokens import DeviceTokenAuthentication

    class SomeOtherTokenAuthentication(DeviceTokenAuthentication):
        pass

    class SomeOtherSessionAuthentication(PlatformSessionAuthentication):
        pass

    class ThrowawayView(APIView):
        authentication_classes = [SomeOtherTokenAuthentication, SomeOtherSessionAuthentication]

    authenticators = [type(authenticator) for authenticator in ThrowawayView().get_authenticators()]
    assert accepts_a_token(authenticators)
    assert accepts_a_session(authenticators)
    assert accepts_a_session([PlatformSessionAuthentication])
    assert not accepts_a_token([PlatformSessionAuthentication])
    assert not accepts_a_session([DeviceTokenAuthentication])


def test_the_device_sign_in_has_no_authenticator_so_a_session_cannot_stand_in_for_the_password():
    signing_in = [authenticators for endpoint, authenticators in _built_views()
                  if endpoint.name == "auth-device-token"]
    assert signing_in == [[]]


@pytest.mark.django_db
def test_a_device_token_opens_no_protected_route_outside_the_token_routes(session_client):
    """With a valid token from each role and no cookie, every protected route and method that is not
    in TOKEN_ROUTES answers 401, the session's 401. A fresh client for each request, so that no
    cookie a reply sets (the csrftoken auth-me sends with its 401) rides on the next. The token is
    shown to have been live throughout: afterwards the route that accepts it still does."""
    from django.urls import reverse

    from apps.api.tests.cr06_routes import REVOKE_URL, make_token, token_client
    from apps.api.tests.dual_role_matrix import enumerate_endpoints

    _, token = make_token(session_client.user)
    failures, swept = [], 0
    for endpoint in enumerate_endpoints():
        if not endpoint.protected or (endpoint.name, endpoint.method) in TOKEN_ROUTES:
            continue
        url = reverse(endpoint.name, kwargs=endpoint.reverse_kwargs)
        response = token_client(token).generic(
            endpoint.method, url, data="{}", content_type="application/json"
        )
        swept += 1
        if response.status_code != 401 or response.get("WWW-Authenticate") != "Session":
            failures.append((endpoint.method, url, response.status_code))
    assert not failures, failures
    assert swept > 50  # every protected route, not a handful
    assert token_client(token).post(REVOKE_URL).status_code == 204


@pytest.mark.django_db
def test_each_token_route_refuses_a_session(session_client):
    """A signed-in session, from each role, is the 401 a request with no credentials gets on every
    token route, naming the Bearer scheme, and changes nothing."""
    from django.urls import reverse

    from apps.api.tests.cr06_routes import make_token
    from apps.applications.models import DeviceToken

    make_token(session_client.user)
    for name, method in sorted(TOKEN_ROUTES):
        response = session_client.client.generic(method, reverse(name))
        assert response.status_code == 401, name
        assert response["WWW-Authenticate"] == "Bearer", name
        assert response.json() == {"detail": "Authentication credentials were not provided."}
    assert DeviceToken.objects.filter(user=session_client.user).count() == 1
