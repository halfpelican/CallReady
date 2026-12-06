"""CallReady's device tokens (CR-06, S2-4): how the phone signs in, and how a request carrying a
token is judged. The design is the repository root's
``docs/decisions/2026-11-29-C-02-device-token-sign-in.md``, "Addition, S2-4": Benjamin's nine
rulings and the design review's four constraints. The routes are ``apps/api/application_devices.py``
and the table is ``DeviceToken`` (``apps/applications/models.py``).

**The token** is ``secrets.token_urlsafe(32)``: 32 random bytes, written as 43 characters of
URL-safe base64. The sign-in route returns it once. The server stores only its SHA-256, in hex, and
finds a token by hashing what a request presents. Nothing here logs a token, its hash or an
``Authorization`` header, returns a token a second time, or puts one in an exception's message.
``issue_device_token`` and ``DeviceTokenAuthentication.authenticate`` are marked
``sensitive_variables``, and so is the sign-in handler, so an error report Django builds while
``DEBUG`` is off shows none of their local variables, nor those of the code they call. The one
exception is Django's own: ``django.contrib.auth.authenticate`` carries a narrower marking, of
``credentials`` alone, and Django applies the nearest marking, so an error raised inside the
authentication backend is reported exactly as it is for the platform's login. Django's filter does
nothing while ``DEBUG`` is on: its debug page then shows every frame's variables, these included, as
it always has for the platform's login.

**One test of whether a token is live,** ``is_live(token, now)``, made on the token's stored values
before anything is written (the design review's fourth constraint). A token is live while all four
hold:

1. its fingerprint is the fingerprint of the user's stored password now (ruling 6);
2. the user's password is usable, so an account retired as D-89 retires one has no live token;
3. ``now`` is before ``last_used_at`` + ``DEVICE_TOKEN_IDLE_LIFETIME``, 90 days (ruling 4);
4. ``now`` is before ``created_at`` + ``DEVICE_TOKEN_MAXIMUM_LIFETIME``, 365 days (ruling 5).

The authenticator, the device list's ``valid`` and the sign-in's pruning all ask it. Only once a
token is found live does the authenticator write ``last_used_at`` (``record_use``): one conditional
UPDATE that moves it at most once every ``DEVICE_TOKEN_USE_RECORD_INTERVAL`` (an hour) and never
backwards, with no row lock. So a token can stop working up to an hour early, never late, and a
refused token writes nothing.

**Ruling 6 without a hook.** The fingerprint is the SHA-256 of the stored password hash. It is not a
secret and does not depend on ``SECRET_KEY``, so rotating the key ends no token. Every way a
password changes stores a new hash, bcrypt's carrying a fresh salt even for the same password, and
so ends every token on the account: the change route, the reset route, ``manage.py changepassword``,
``set_unusable_password()`` and any other ``set_password()`` that is saved. So does a sign-in, on
either route, that upgrades how the password is stored (Django's ``check_password`` rehashes under a
new hasher or work factor and saves the new hash), as it ends the account's other sessions. That is
over-cautious, not unsafe.

**The fingerprint comes from the password that was verified** (the design review's third
constraint). ``issue_device_token`` takes it from the user ``authenticate()`` returned, and the
sign-in route issues nothing unless that hash is still the one in the account's row read under the
row lock (``fingerprint_is_current``).

**A token is its user and nothing more** (C-15). The authenticator loads the user, with their role,
fresh on every request, as session authentication does, so every permission and every scope is
read as it is now. It authenticates only on the routes that name it (ruling 2), and it is never one
of ``DEFAULT_AUTHENTICATION_CLASSES``. It runs no CSRF check: a browser never adds an
``Authorization: Bearer`` header by itself, and no route accepts both a token and a session.

**What a lock does not touch.** FR-02's lockout stops new sign-ins, on both routes, and nothing
else: a phone already signed in keeps working while its account is locked (C-02's design).
"""

import hashlib
import re
import secrets

from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header

from apps.applications.models import DeviceToken
from apps.core.constants import (
    DEVICE_TOKEN_IDLE_LIFETIME,
    DEVICE_TOKEN_MAXIMUM_LIFETIME,
    DEVICE_TOKEN_USE_RECORD_INTERVAL,
)

# How many random bytes a token carries, and the length of ``secrets.token_urlsafe`` of them:
# URL-safe base64 with its padding removed, 4 characters for every 3 bytes, rounded up.
TOKEN_BYTES = 32
TOKEN_CHARACTERS = 43
# Everything a token can be: exactly TOKEN_CHARACTERS of the URL-safe base64 alphabet. A value of
# any other shape is refused before anything is read from the database.
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{%d}" % TOKEN_CHARACTERS)

# The one scheme a token is presented under, compared without regard to case (RFC 9110 section
# 11.1), and what ``WWW-Authenticate`` names on a token route's 401.
BEARER_SCHEME = "Bearer"
_BEARER_KEYWORD = BEARER_SCHEME.lower().encode("ascii")

# The one 401 for every Bearer value that is not a live token: malformed, the wrong length, not
# ASCII, unknown, revoked, expired, issued under an earlier password, or belonging to an account
# whose password is unusable. One fixed text, so the reply never says which. The phone answers any
# 401 from a token route by deleting its token and asking for a sign-in (C-02, S4-2's row).
DEVICE_TOKEN_REFUSED_MESSAGE = "This device is not signed in, or its sign-in has ended. Sign in again."


def token_hash(token: str) -> str:
    """The SHA-256 of a token, in hex: what ``DeviceToken.token_hash`` stores and is looked up by."""
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def password_fingerprint(stored_password: str) -> str:
    """The SHA-256, in hex, of a stored password hash (the ``password_hash`` column): what
    ``DeviceToken.password_fingerprint`` records. Not keyed, so independent of ``SECRET_KEY``."""
    return hashlib.sha256(stored_password.encode("utf-8")).hexdigest()


def fingerprint_is_current(fingerprint: str, user) -> bool:
    """Whether ``fingerprint`` is the fingerprint of ``user``'s stored password as this instance
    holds it. Compared in constant time."""
    return constant_time_compare(fingerprint, password_fingerprint(user.password))


def is_live(token: DeviceToken, now) -> bool:
    """Whether ``token`` works at ``now``, judged on its stored values and its user's stored
    password, as ``token.user`` holds them (the module docstring's four conditions). Writes
    nothing. The one test of liveness: the authenticator, the device list and the sign-in's pruning
    all use it."""
    user = token.user
    return (
        user.has_usable_password()
        and fingerprint_is_current(token.password_fingerprint, user)
        and now < token.last_used_at + DEVICE_TOKEN_IDLE_LIFETIME
        and now < token.created_at + DEVICE_TOKEN_MAXIMUM_LIFETIME
    )


def record_use(token: DeviceToken, now) -> bool:
    """Move ``token``'s ``last_used_at`` to ``now`` if it was last written at least
    ``DEVICE_TOKEN_USE_RECORD_INTERVAL`` before ``now``; return whether it moved.

    Called only for a token ``is_live`` has passed. One UPDATE whose condition is the stored value,
    so it takes no lock beyond the row write itself, two requests at once write it once, and a
    stored time later than ``now`` (another process's clock ahead of this one's) is never moved
    back.

    Most requests come within the interval, so the time ``token`` was loaded with is checked first
    and no UPDATE is sent when it is not yet due. That saves a statement and changes no answer: the
    stored value can only have moved forward since it was loaded, so a token not due as loaded is
    not due as stored either, and a token due as loaded is still decided by the UPDATE's condition.
    """
    if token.last_used_at > now - DEVICE_TOKEN_USE_RECORD_INTERVAL:
        return False
    moved = DeviceToken.objects.filter(
        pk=token.pk, last_used_at__lte=now - DEVICE_TOKEN_USE_RECORD_INTERVAL
    ).update(last_used_at=now)
    if moved:
        token.last_used_at = now
    return bool(moved)


@sensitive_variables()
def issue_device_token(user, name: str, *, now) -> tuple[DeviceToken, str]:
    """Make a token for ``user``, record it, and return the row and the token. The token is
    returned here and nowhere else; only its hash is stored.

    ``user`` is the user ``authenticate()`` returned, and the fingerprint is of the hash it carries,
    the one the password was verified against (the design review's third constraint): the sign-in
    route calls this only once ``fingerprint_is_current`` has found that hash still in the locked
    row. Both times are ``now``.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    device = DeviceToken.objects.create(
        user=user,
        name=name,
        token_hash=token_hash(token),
        password_fingerprint=password_fingerprint(user.password),
        created_at=now,
        last_used_at=now,
    )
    return device, token


def delete_dead_tokens(account, now) -> int:
    """Delete every token of ``account`` that ``is_live`` finds dead at ``now``, judged against the
    password ``account`` holds; return how many. The sign-in calls it under the account's row lock,
    before it counts the live ones, so a password change, which kills every token, does not fill
    the cap. A row ``account.device_tokens`` returns carries ``account`` as its user, so each
    token is judged on the locked row."""
    dead = [token.pk for token in account.device_tokens.all() if not is_live(token, now)]
    if dead:
        DeviceToken.objects.filter(pk__in=dead).delete()
    return len(dead)


def _refused():
    return exceptions.AuthenticationFailed(DEVICE_TOKEN_REFUSED_MESSAGE)


class DeviceTokenAuthentication(BaseAuthentication):
    """``Authorization: Bearer <token>``, and nothing else (C-02's design). It is named by the
    routes that accept a token and by no other, and never added to ``DEFAULT_AUTHENTICATION_CLASSES``
    (ruling 2; ``apps/api/tests/test_configuration.py`` holds both to a list).

    - **No ``Authorization`` header, or another scheme** (``Basic``, ``Session``...): ``None``. The
      request is anonymous here, and a route that names only this authenticator answers its 401. A
      token in the query string, the body or a cookie is never read.
    - **A Bearer value that is not a live token** (malformed, the wrong length, not ASCII, unknown or
      dead): one 401 with ``DEVICE_TOKEN_REFUSED_MESSAGE``, the same for every case, and nothing is
      written.
    - **A live token:** ``(user, token)``. The user, and their role, are loaded with the token on
      this request, so a role changed since the last request is the role this one is decided on.
      ``request.auth`` is the token row, which the self-revoke route deletes by its id.

    ``authenticate_header`` names the scheme, so DRF keeps the 401 a 401 rather than turning it
    into a 403 (``apps/api/authentication.py`` says why), and sends ``WWW-Authenticate: Bearer``.
    Nothing here reads or writes ``request.session``. The session middleware, the project's subclass
    of Django's (``config/middleware.py``, since S3-2b), still acts on a session cookie the request
    carries, before and after the view; ``apps/api/application_devices.py`` says what each kind of
    cookie gets back.
    """

    def authenticate_header(self, request):
        return BEARER_SCHEME

    @sensitive_variables()
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != _BEARER_KEYWORD:
            return None
        # One value after the scheme, ASCII, of a token's exact shape; anything else is refused
        # before the database is asked. ``isascii`` is checked before decoding, so no decoding
        # error, which would quote the bytes it failed on, is ever raised.
        if len(parts) != 2 or not parts[1].isascii():
            raise _refused()
        presented = parts[1].decode("ascii")
        if not TOKEN_SHAPE.fullmatch(presented):
            raise _refused()
        token = (
            DeviceToken.objects.select_related("user", "user__role")
            .filter(token_hash=token_hash(presented))
            .first()
        )
        now = timezone.now()
        if token is None or not is_live(token, now):
            raise _refused()
        record_use(token, now)
        return token.user, token
