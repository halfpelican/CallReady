"""Shared by the CR-06 device token tests (S2-4; C-02, "Addition, S2-4"): the addresses, a sign-in
on either route, a token made without the sign-in route, and a client that carries a token and no
cookie.

Every address and name is invented. The phone names are labels a person might type, never a
hardware identifier (C-02, S4-2's row).
"""

import datetime

from django.utils import timezone
from rest_framework.test import APIClient

from apps.applications.device_tokens import issue_device_token
from conftest import PASSWORD

# Every (route name, method) that accepts a device token, written here by hand so that a ticket adds
# a route on purpose (C-02 ruling 2 and the design review's first constraint). S2-4: the phone's
# sign-out. S2-5: the phone's sync. S6-4 adds the after-call note (C-02, "What later tickets pick
# up"). A route here accepts a token and nothing else. test_configuration.py compares every route's
# own authenticators with it and sweeps every other protected route with a token; test_rbac.py
# expects the Bearer scheme on these routes' 401.
TOKEN_ROUTES = {
    ("auth-device-token-revoke", "POST"),
    ("sync", "GET"),
}

LOGIN_URL = "/api/auth/login"
SIGN_IN_URL = "/api/auth/device-token"
REVOKE_URL = "/api/auth/device-token/revoke"
DEVICES_URL = "/api/devices"
SYNC_URL = "/api/sync"
PHONE_NAME = "Test phone"


def device_url(device_id) -> str:
    return f"{DEVICES_URL}/{device_id}"


def device_sign_in(client, email, password=PASSWORD, device_name=PHONE_NAME, **extra):
    return client.post(
        SIGN_IN_URL, {"email": email, "password": password, "device_name": device_name},
        format="json", **extra,
    )


def web_login(client, email, password=PASSWORD, **extra):
    return client.post(LOGIN_URL, {"email": email, "password": password}, format="json", **extra)


# The two routes that take a password, by name, for the tests parametrized over both (C-02, ruling
# 7: one credential and lockout decision). Each sends what its route needs besides the email and
# the password, so a refusal is the decision's and never the body's.
SIGN_IN_ROUTES = {"login": web_login, "device": device_sign_in}


def make_token(user, name=PHONE_NAME, *, now=None, age=datetime.timedelta(0)):
    """A token for ``user`` made as the sign-in route makes one, without the route, its hash or its
    throttle: ``issue_device_token``, with the fingerprint of the hash ``user`` holds. ``age`` sets
    both times that far back. Returns ``(row, token)``."""
    issued_at = (now or timezone.now()) - age
    return issue_device_token(user, name, now=issued_at)


def bearer(token) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def token_client(token) -> APIClient:
    """A client that sends ``Authorization: Bearer <token>`` on every request and holds no cookie."""
    client = APIClient()
    client.credentials(**bearer(token))
    return client
