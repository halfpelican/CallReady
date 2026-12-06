"""CallReady CR-06 (S3-2b; C-12, "Addition, S3-2b"; C-21, ruling 5): the sync's two slots, and the
reply let go at the response's close (``apps/api/application_sync.py``,
``apps/api/application_sync_slot.py``).

- **The refusals**, from both roles: a second sync of the same user while the first is still held
  is 429 ``sync_in_flight``; a sync while another user's holds the server's one slot is 429
  ``sync_busy``, and gives its own slot back. Both carry ``Retry-After`` and run none of the reads,
  and neither is cached. The codes and the 60 seconds are pinned as the contract states them.
- **The order and the budget**: the rate's 429 comes before the slots', a slot's 429 spends the
  rate as every request past the token does, and another method is the 405 without touching a
  held slot.
- **When the slots are released**: not when the view returns; at the response's close, whether the
  server took all of the content or none; on an exception while building and while rendering; and
  once only, so a late second close cannot free a later sync's slots.
- **When another response leaves in the sync's place**: a middleware below every other that raises
  after the view, one that answers in its place, and the session middleware raising Django's
  ``SessionInterrupted`` (answered 400) each leave no slot held (``ReleaseSyncSlotsMiddleware``);
  without that middleware each of the three leaves both held.
  A session cookie holding a NUL, ``security-reviewer``'s request, does not fail the sync.
- **The reply is let go at the close**: with the garbage collector off, the closed response is freed
  by reference counting alone, called as a view and called through Django's WSGI handler as Waitress
  calls it; without the close's two cuts it stays alive in DRF's reference cycles.

A sync held open is made by calling the view directly (``APIRequestFactory``), which returns the
response as ``get`` built it: before Django renders it, and before any server takes or closes it.
Every name and address is invented (the root CLAUDE.md allows no real personal data).
"""

import gc
import weakref

import pytest
from django.conf import settings
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.backends.db import SessionStore
from django.core.cache import cache
from django.core.handlers.wsgi import WSGIHandler
from django.core.signals import request_finished, request_started
from django.db import DatabaseError, close_old_connections, connection
from django.http import HttpResponse
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.throttling import ScopedRateThrottle

from apps.api import application_sync
from apps.api.application_sync import SYNC_REFUSAL_MESSAGES, SyncResponse, SyncView
from apps.api.application_sync_slot import sync_server_slot_key, sync_slot_key
from apps.api.tests.cr06_routes import SYNC_URL, make_token, token_client
from apps.api.tests.test_never_cache import assert_never_cached
from apps.applications.tests.builders import make_application, make_contact, make_phone_number
from apps.core.constants import (
    MAXIMUM_SYNCS_IN_FLIGHT,
    SYNC_BUSY_CODE,
    SYNC_IN_FLIGHT_CODE,
    SYNC_REFUSED_RETRY_SECONDS,
    SYNC_THROTTLE_RATE,
)

pytestmark = pytest.mark.django_db

SYNC_LIMIT = ScopedRateThrottle().parse_rate(SYNC_THROTTLE_RATE)[0]
MOBILE = "0491 570 156"  # on the phone's fiction allow-list (AcmaFictionNumbers.kt)
READ_TABLES = ('"applications"', '"contacts"', '"phone_numbers"', '"application_documents"',
               '"application_meetings"', 'FROM "users"')


def some_data(user):
    application = make_application(user)
    make_phone_number(make_contact(application), MOBILE)
    return application


def held_sync(user):
    """A sync whose view has returned and whose response is neither rendered nor closed: what the
    WSGI handler has in hand before the server takes the reply."""
    request = APIRequestFactory().get(SYNC_URL)
    force_authenticate(request, user=user)
    response = SyncView.as_view()(request)
    assert response.status_code == 200
    assert isinstance(response, SyncResponse)
    return response


def close(response):
    """Close ``response`` as the server would, holding Django's ``close_old_connections`` off the
    ``request_finished`` signal the close sends, as Django's test client does: inside a test's
    transaction it would close the test's own database connection."""
    request_finished.disconnect(close_old_connections)
    try:
        response.close()
    finally:
        request_finished.connect(close_old_connections)


def slots_held(user) -> tuple[bool, bool]:
    """Whether ``user``'s slot and the server's first slot are held now."""
    return cache.get(sync_slot_key(user)) is not None, cache.get(sync_server_slot_key(0)) is not None


def assert_slot_refusal(response, code):
    assert response.status_code == 429, response.content
    assert response.json() == {"detail": SYNC_REFUSAL_MESSAGES[code], "code": code}
    assert response["Retry-After"] == str(SYNC_REFUSED_RETRY_SECONDS)


def test_the_whole_server_figure_is_one():
    """Benjamin's ruling 1 on the measurement (C-12, "Addition, S3-2b")."""
    assert MAXIMUM_SYNCS_IN_FLIGHT == 1


def test_the_codes_and_the_retry_after_are_the_values_the_contract_states():
    """``docs/api-contract.md`` restates these literally, and the phone's copy (S4-3) will be pinned
    against them; Retry-After is Benjamin's ruling 5 on the measurement (C-12)."""
    assert SYNC_IN_FLIGHT_CODE == "sync_in_flight"
    assert SYNC_BUSY_CODE == "sync_busy"
    assert SYNC_REFUSED_RETRY_SECONDS == 60


# --- The refusals ---------------------------------------------------------------------------------


def test_a_second_sync_of_the_same_user_is_429_sync_in_flight_and_runs_no_read(session_client):
    user = session_client.user
    some_data(user)
    first = held_sync(user)
    _, token = make_token(user)

    with CaptureQueriesContext(connection) as queries:
        second = token_client(token).get(SYNC_URL)

    assert_slot_refusal(second, SYNC_IN_FLIGHT_CODE)
    sql = [query["sql"] for query in queries.captured_queries]
    assert len(sql) == 1 and 'FROM "device_tokens"' in sql[0], sql  # the token's lookup alone
    assert not [statement for statement in sql for table in READ_TABLES if table in statement]

    first.render()
    close(first)
    assert token_client(token).get(SYNC_URL).status_code == 200


def test_a_sync_while_another_user_holds_the_server_slot_is_429_sync_busy(employee, administrator):
    """Each role meets the other's sync: the refused request runs no read and gives its own slot
    back at once, so it syncs as soon as the other's is closed."""
    for holder, waiter in ((employee, administrator), (administrator, employee)):
        some_data(waiter)
        held = held_sync(holder)
        _, token = make_token(waiter)

        with CaptureQueriesContext(connection) as queries:
            refused = token_client(token).get(SYNC_URL)

        assert_slot_refusal(refused, SYNC_BUSY_CODE)
        assert len(queries.captured_queries) == 1, queries.captured_queries
        assert slots_held(waiter) == (False, True)  # its own given back; the holder's still held

        held.render()
        close(held)
        assert slots_held(holder) == (False, False)
        assert token_client(token).get(SYNC_URL).status_code == 200


def test_the_refusals_are_never_cached(employee, administrator):
    held = held_sync(employee)
    _, own = make_token(employee)
    in_flight = token_client(own).get(SYNC_URL)
    assert_slot_refusal(in_flight, SYNC_IN_FLIGHT_CODE)
    assert_never_cached(in_flight, "the sync's 429 sync_in_flight")

    _, other = make_token(administrator)
    busy = token_client(other).get(SYNC_URL)
    assert_slot_refusal(busy, SYNC_BUSY_CODE)
    assert_never_cached(busy, "the sync's 429 sync_busy")
    close(held)


@pytest.mark.parametrize("method", ["post", "head"])
def test_another_method_while_the_slot_is_held_is_the_405_and_leaves_the_slot_held(session_client, method):
    """The contract's order: the 405 comes before the slots, so it neither waits on nor frees them."""
    held = held_sync(session_client.user)
    _, token = make_token(session_client.user)
    response = getattr(token_client(token), method)(SYNC_URL)
    assert response.status_code == 405
    assert slots_held(session_client.user) == (True, True)
    close(held)
    assert slots_held(session_client.user) == (False, False)


# --- The order against the rate, and the budget ------------------------------------------------------


def test_a_slot_refusal_spends_the_rate_and_past_it_the_rates_429_comes_first(employee, administrator):
    """The rate is checked in DRF's ``initial()``, before the view takes a slot, as on the
    transcription route: each sync_busy spends one of the user's SYNC_LIMIT, and past the limit the
    rate's 429, whose body has no ``code``, comes while the slot is still held."""
    held = held_sync(administrator)
    _, token = make_token(employee)
    client = token_client(token)
    for number in range(SYNC_LIMIT):
        assert_slot_refusal(client.get(SYNC_URL), SYNC_BUSY_CODE)

    throttled = client.get(SYNC_URL)
    assert throttled.status_code == 429
    assert set(throttled.json()) == {"detail"}

    close(held)
    assert client.get(SYNC_URL).status_code == 429  # the budget, not the slot, refuses it now


# --- When the slots are released ----------------------------------------------------------------------


def test_the_slots_are_held_after_the_view_returns_and_released_at_the_close(session_client):
    user = session_client.user
    some_data(user)
    response = held_sync(user)
    assert slots_held(user) == (True, True)

    response.render()
    assert slots_held(user) == (True, True)  # rendered, not yet taken by the server

    close(response)
    assert slots_held(user) == (False, False)


def test_a_sync_through_the_test_client_holds_nothing_afterwards(session_client):
    """Django's test client, like Waitress, closes a response once it has its content."""
    some_data(session_client.user)
    _, token = make_token(session_client.user)
    assert token_client(token).get(SYNC_URL).status_code == 200
    assert slots_held(session_client.user) == (False, False)


def test_a_close_without_the_content_taken_still_releases(session_client):
    """What a server does when the client has gone: it stops taking the content and closes the
    response. Waitress's task closes it in a ``finally`` whatever stopped it."""
    response = held_sync(session_client.user)
    response.render()
    iter(response)  # the server's iterator, never read
    close(response)
    assert slots_held(session_client.user) == (False, False)


def test_an_exception_while_building_releases_the_slots(session_client, monkeypatch):
    def broken(request):
        raise RuntimeError("the build failed")

    monkeypatch.setattr(application_sync, "sync_reply", broken)
    _, token = make_token(session_client.user)
    with pytest.raises(RuntimeError, match="the build failed"):
        token_client(token).get(SYNC_URL)
    assert slots_held(session_client.user) == (False, False)


def test_a_snapshot_refused_inside_another_transaction_releases_the_slots(session_client, monkeypatch):
    """The 500 ``one_snapshot`` gives with ATOMIC_REQUESTS on (test_cr06_sync.py) holds nothing."""
    _, token = make_token(session_client.user)
    monkeypatch.setitem(connection.settings_dict, "ATOMIC_REQUESTS", True)
    with pytest.raises(RuntimeError, match="durable atomic block"):
        token_client(token).get(SYNC_URL)
    assert slots_held(session_client.user) == (False, False)


def test_an_exception_while_rendering_releases_the_slots(session_client, monkeypatch):
    """Django renders the response after the view returns; a failure there means Django answers its
    own 500 and never closes this response, so the rendering releases."""
    def broken(self, data, accepted_media_type=None, renderer_context=None):
        raise ValueError("the rendering failed")

    some_data(session_client.user)
    monkeypatch.setattr(JSONRenderer, "render", broken)
    _, token = make_token(session_client.user)
    with pytest.raises(ValueError, match="the rendering failed"):
        token_client(token).get(SYNC_URL)
    assert slots_held(session_client.user) == (False, False)


def test_a_second_close_does_not_free_a_later_syncs_slots(session_client):
    user = session_client.user
    first = held_sync(user)
    first.render()
    close(first)

    second = held_sync(user)
    close(first)
    assert slots_held(user) == (True, True)
    close(second)
    assert slots_held(user) == (False, False)


# --- The reply is let go at the close --------------------------------------------------------------


@pytest.fixture
def no_garbage_collection():
    """The cyclic collector off for the test, so only reference counting can free anything."""
    gc.collect()
    gc.disable()
    yield
    gc.enable()


def test_a_closed_response_is_freed_by_reference_counting_alone(session_client, no_garbage_collection):
    """Called as a view: once closed and dropped, the response, and with it the reply's data and
    rendered bytes, is gone with the collector off. Without the close's two cuts DRF's cycles
    (the response in its own ``renderer_context``, and the view's ``response``) keep it alive."""
    some_data(session_client.user)
    response = held_sync(session_client.user)
    response.render()
    view = response.renderer_context["view"]
    assert view.response is response
    freed = weakref.ref(response)

    close(response)
    assert view.response is None
    assert response.renderer_context is None
    del response

    assert freed() is None


def test_without_the_two_cuts_a_closed_response_outlives_its_last_name(
    session_client, no_garbage_collection, monkeypatch
):
    """The contrast that shows the test above fails without the fix: the same close with Django's
    own close and the release, but without cutting the two links, leaves the closed response alive,
    held by DRF's cycles, until a collection frees it."""
    def close_without_the_cuts(self):
        Response.close(self)
        self.sync_slots.release()

    monkeypatch.setattr(SyncResponse, "close", close_without_the_cuts)
    some_data(session_client.user)
    response = held_sync(session_client.user)
    response.render()
    freed = weakref.ref(response)

    close(response)
    del response

    assert freed() is not None
    gc.collect()
    assert freed() is None


def test_through_djangos_wsgi_handler_the_closed_response_is_freed_by_reference_counting(
    session_client, no_garbage_collection
):
    """As Waitress calls the application (``waitress/task.py``, ``execute``): the WSGI handler with
    every middleware, the app iterator read and closed, then dropped. Django's test client is not
    used, because it ties its own cycle into every response (``response.json``). The handler's
    ``request_started`` and ``request_finished`` would close this test's database connection, so
    ``close_old_connections`` is held off them, as Django's test client does."""
    some_data(session_client.user)
    _, token = make_token(session_client.user)
    environ = RequestFactory().get(SYNC_URL, HTTP_AUTHORIZATION=f"Bearer {token}").environ
    statuses = []

    request_started.disconnect(close_old_connections)
    request_finished.disconnect(close_old_connections)
    try:
        app_iter = WSGIHandler()(environ, lambda status, headers, exc_info=None: statuses.append(status))
        body = b"".join(app_iter)
        app_iter.close()
    finally:
        request_started.connect(close_old_connections)
        request_finished.connect(close_old_connections)

    assert statuses == ["200 OK"]
    assert body.startswith(b"[{")
    assert slots_held(session_client.user) == (False, False)
    freed = weakref.ref(app_iter)
    del app_iter
    assert freed() is None


# --- Another response leaving in the sync's place --------------------------------------------------------

RELEASE_MIDDLEWARE = "apps.api.application_sync_slot.ReleaseSyncSlotsMiddleware"


class RaisesAfterTheView:
    """A middleware below every other that fails once the view has answered, as a database failure
    while the session is saved would."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        self.get_response(request)
        raise DatabaseError("a later middleware failed")


class AnswersInTheViewsPlace:
    """A middleware below every other that puts a response of its own in the view's place."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        self.get_response(request)
        return HttpResponse("answered in the view's place", status=503)


CASES = ["raises after the view", "answers in the view's place", "session interrupted"]


def send_a_sync_another_response_replaces(case, user, live_session_key, settings_fixture, monkeypatch):
    """One sync of ``user``'s in which another response leaves the middleware stack in the sync's
    place: a middleware below every other raises a database error after the view (Django answers
    500), or one answers 503 of its own, or the session middleware raises Django's
    ``SessionInterrupted`` from ``process_response`` because the live session's row is gone when it
    saves (Django answers 400)."""
    some_data(user)
    _, token = make_token(user)
    if case == "raises after the view":
        settings_fixture.MIDDLEWARE = [*settings_fixture.MIDDLEWARE, f"{__name__}.RaisesAfterTheView"]
        with pytest.raises(DatabaseError, match="a later middleware failed"):
            token_client(token).get(SYNC_URL)
    elif case == "answers in the view's place":
        settings_fixture.MIDDLEWARE = [*settings_fixture.MIDDLEWARE, f"{__name__}.AnswersInTheViewsPlace"]
        response = token_client(token).get(SYNC_URL)
        assert (response.status_code, response.content) == (503, b"answered in the view's place")
    else:
        def gone(self, must_create=False):
            raise UpdateError

        monkeypatch.setattr(SessionStore, "save", gone)
        response = token_client(token).get(
            SYNC_URL, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={live_session_key}"
        )
        assert response.status_code == 400


def test_the_release_middleware_sits_directly_below_the_never_cache_middleware():
    assert settings.MIDDLEWARE[:2] == ["config.middleware.NeverCacheApiMiddleware", RELEASE_MIDDLEWARE]


@pytest.mark.parametrize("case", CASES)
def test_another_response_leaving_in_the_syncs_place_leaves_no_slot_held(
    session_client, settings, monkeypatch, case
):
    live_session_key = session_client.client.cookies[settings.SESSION_COOKIE_NAME].value
    send_a_sync_another_response_replaces(case, session_client.user, live_session_key, settings, monkeypatch)
    assert slots_held(session_client.user) == (False, False)


@pytest.mark.parametrize("case", CASES)
def test_without_the_release_middleware_each_case_leaves_both_slots_held(
    session_client, settings, monkeypatch, case
):
    """The contrast that shows each case of the test above fails without
    ``ReleaseSyncSlotsMiddleware``: the sync's response is never closed, so nothing else frees the
    slots."""
    settings.MIDDLEWARE = [entry for entry in settings.MIDDLEWARE if entry != RELEASE_MIDDLEWARE]
    live_session_key = session_client.client.cookies[settings.SESSION_COOKIE_NAME].value
    send_a_sync_another_response_replaces(case, session_client.user, live_session_key, settings, monkeypatch)
    assert slots_held(session_client.user) == (True, True)


# Escaped as Django's cookie parser reads it: a backslash and 000 inside quotes becomes a NUL.
NUL_COOKIE = 'sessionid="aaaaaaaa' + chr(92) + '000bbbbbbbb"'


def test_a_session_cookie_holding_a_nul_does_not_fail_the_sync_or_hold_its_slots(session_client):
    """``security-reviewer``'s request (S3-2b): before the shape check the session lookup after the
    view raised a ``DataError``, Django answered 500, and both slots stayed held for the timeout."""
    some_data(session_client.user)
    _, token = make_token(session_client.user)
    client = token_client(token)

    response = client.get(SYNC_URL, HTTP_COOKIE=NUL_COOKIE)

    assert response.status_code == 200
    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert (cookie.value, cookie["max-age"]) == ("", 0)
    assert slots_held(session_client.user) == (False, False)
    assert client.get(SYNC_URL).status_code == 200
