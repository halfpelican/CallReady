"""CallReady's device token routes (CR-06, S2-4; C-02, "Addition, S2-4"): the phone signs in with
the account's password and gets a token, signs itself out with that token, and the web app lists
and revokes the account's devices with a session. The contract is ``docs/api-contract.md``,
"CallReady — CR-06 device tokens"; the tokens themselves are ``apps/applications/device_tokens.py``.
Named ``application_*.py``, as CallReady's modules in this package are, so that the checks that scan
CallReady's code (``apps/applications/tests/test_links.py``) read this one too.

**Four routes, and which way in each takes** (ruling 2). A token is accepted only where a route
names ``DeviceTokenAuthentication``, and a session only where it names the session authenticator;
no route names both. ``apps/api/tests/test_configuration.py`` holds the routes that accept a token
to a list written in the test, and presents a valid token to every other protected route.

- ``POST /api/auth/device-token``, the sign-in: no authenticator at all, so a session can never
  stand in for the password; anonymous (``AllowAny``), JSON only, in the ``auth`` rate per client
  address as login is. It creates no session of its own and sets no cookie itself. What the
  session middleware does with a cookie the request carries is the same here as on the self-revoke,
  and is in three cases: no cookie, nothing comes back, which is the phone's case; a cookie naming a
  live session, that session's cookie comes back refreshed under the same key; a cookie naming no
  live session (made up, expired, or signed out), the cookie is deleted and no session row is
  written, as on every session-authenticated route. Until S3-2b the third wrote a new, empty,
  signed-out row, because neither route loads the session; the project's session middleware now
  loads it before it saves (``config/middleware.py``; C-02, the S3-2 row). A value that cannot be a
  session key is treated as no cookie: deleted, with no query. Nobody is signed in by any of these
  (``apps/api/tests/test_cr06_device_sign_in.py`` pins the three cases).
- ``POST /api/auth/device-token/revoke``, the phone's sign-out: a token and nothing else.
- ``GET /api/devices`` and ``DELETE /api/devices/{id}``: a session and nothing else, the platform's
  default, CSRF-checked on the DELETE as every unsafe request from a session is.

**Any signed-in account, of either role, for its own devices only** (C-15). No permission code is
checked and no role is compared: a token is its owner's to see and revoke, as an application is.
Another user's device id is the same 404 as an id that names nothing.

**The sign-in shares login's decision** (ruling 7, the design review's second constraint):
``LoginView.decide_credentials`` in ``apps/api/views.py``. So the 400 for a malformed address, the
401 for an unknown address or a wrong password, the lock, its 403, its notice ceiling and its
LoginAttempts row, and the counting, are login's own lines, and each refusal is login's reply byte
for byte for the same cause. One failure counter serves both routes. Only once the password has
counted and the account is not locked does this route take its own step, ``issue``, still under the
account's row lock:

1. **The password must still be the one verified** (the third constraint). If the account's row,
   read under the lock, no longer holds the hash ``authenticate()`` checked, a password change
   committed in between: nothing is issued, and the reply is the ordinary 401, with nothing counted
   and nothing cleared.
2. **The cap** (``MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT``, 10): the account's dead tokens are deleted,
   then the rest counted; at the cap the reply is ``409 too_many_devices`` and no token is issued.
   It is reached only with the right password on an account that is not locked, and it clears the
   failure counter as a success does.
3. **The token**, made and recorded in the same transaction, and returned once.

**The order of refusals** on the sign-in: the ``auth`` rate's 429, the 415 for a body that is not
JSON, the 400s (every field, the device name included, before any password is checked), then
login's 401 and 403, the third constraint's 401, then the cap's 409. On the device delete: the 401,
the CSRF 403, the ``devices`` rate's 429, then the 404.

**Nothing here logs**, and nothing returns a token but the sign-in's 201: no token, hash,
fingerprint, password or ``Authorization`` header reaches a log, an error or another reply. The
sign-in handler is marked ``sensitive_variables``, which hides its variables, and those of the code
it calls, from an error report built while ``DEBUG`` is off (``apps/applications/device_tokens.py``
names the one exception, Django's own ``authenticate()``, and says what ``DEBUG`` on shows).
"""

import unicodedata

from django.http import Http404
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.api.serializers import LoginSerializer
from apps.api.views import LoginView
from apps.applications.device_tokens import (
    DeviceTokenAuthentication,
    delete_dead_tokens,
    fingerprint_is_current,
    is_live,
    issue_device_token,
    password_fingerprint,
)
from apps.applications.models import DeviceToken
from apps.core.constants import DEVICE_NAME_MAX_LENGTH, MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT

# The cap's 409, worded as the applications routes word theirs: the limit, and what to do.
TOO_MANY_DEVICES_CODE = "too_many_devices"
TOO_MANY_DEVICES_MESSAGE = (
    f"This account already has {MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT} signed-in devices, the most one "
    "account can hold. Sign one out from the device list in the web app, then sign in again. No "
    "token was issued."
)
# DELETE /api/devices/{id}'s one 404, get_object_or_404's own wording, as the applications routes
# restate theirs: someone else's device and an id that names nothing are one answer.
DEVICE_NOT_FOUND_MESSAGE = "No %s matches the given query." % DeviceToken._meta.object_name
# A device name holding a character the device list should never show: a line break or a tab
# inside it, a zero-width character, a direction override that would make the list show something
# other than what was stored, or a code point with no meaning (private use, or unassigned in the
# server's Unicode tables).
DEVICE_NAME_CHARACTERS_MESSAGE = (
    "A device name may not contain control characters, line breaks, invisible formatting "
    "characters, or private-use or unassigned characters."
)
# Unicode's categories refused anywhere in a name: control (Cc), format (Cf, which includes the
# zero-width joiner some emoji sequences use, so such a sequence is refused), line separator (Zl,
# U+2028) and paragraph separator (Zp, U+2029), private use (Co) and unassigned (Cn). DRF's own
# CharField already refuses a NUL and a lone surrogate (Cs).
_REFUSED_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Co", "Cn"})
# A device name that is not a JSON string. DRF's own CharField reads a JSON number as its digits,
# so ``8`` would be stored as "8"; a client that sends one has made a mistake. One fixed message,
# which repeats nothing, as S2-3's link route refuses a number for ``document``.
DEVICE_NAME_NOT_TEXT_MESSAGE = "A device name must be text."


# --- Serializers -------------------------------------------------------------------------------


class StrictCharField(serializers.CharField):
    """Text sent as a JSON string, and only as one: DRF's own ``CharField`` also reads a JSON number
    as its digits. A number, a boolean, a list or an object is refused with
    ``DEVICE_NAME_NOT_TEXT_MESSAGE``; ``null`` keeps DRF's own message."""

    default_error_messages = {"invalid": DEVICE_NAME_NOT_TEXT_MESSAGE}

    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class DeviceSignInSerializer(LoginSerializer):
    """``POST /api/auth/device-token``'s body: ``{"email", "password", "device_name"}``.

    ``email`` and ``password`` are login's own fields, with login's checks and messages, so a 400
    for either is login's 400 for the same input. Login's ``remember`` is removed: it means nothing
    to a token, and an unknown key is ignored, as everywhere in this API. ``device_name`` must be a
    JSON string; it is trimmed, then must hold 1 to ``DEVICE_NAME_MAX_LENGTH`` (100) characters and
    no character of ``_REFUSED_CATEGORIES``. Every field is checked before any password is, so a bad
    name never costs a failed attempt.
    """

    remember = None
    device_name = StrictCharField(max_length=DEVICE_NAME_MAX_LENGTH)

    def validate_device_name(self, value):
        if any(unicodedata.category(character) in _REFUSED_CATEGORIES for character in value):
            raise serializers.ValidationError(DEVICE_NAME_CHARACTERS_MESSAGE)
        return value


class IssuedDeviceSerializer(serializers.ModelSerializer):
    """The ``device`` of the sign-in's 201: what the phone may keep beside its token."""

    class Meta:
        model = DeviceToken
        fields = ("id", "name", "created_at")
        read_only_fields = fields


class DeviceSerializer(serializers.ModelSerializer):
    """One entry of ``GET /api/devices``: exactly these five keys, never the hash or the fingerprint.
    ``valid`` is ``is_live`` at the instant the view passes in ``context["now"]``, one instant for
    the whole list."""

    valid = serializers.SerializerMethodField()

    class Meta:
        model = DeviceToken
        fields = ("id", "name", "created_at", "last_used_at", "valid")
        read_only_fields = fields

    def get_valid(self, token) -> bool:
        return is_live(token, self.context["now"])


# --- Views -------------------------------------------------------------------------------------


class DeviceSignInView(APIView):
    """``POST /api/auth/device-token``: the phone signs in and gets a token. The module docstring
    has the steps and the order of refusals."""

    # No authenticator: a session can never stand in for the password, and the request is
    # anonymous to the throttle, which so counts it per client address whatever cookie it carries.
    authentication_classes = []
    permission_classes = [AllowAny]  # an opt-out, the sixth; config/settings.py lists all six
    parser_classes = [JSONParser]  # JSON only, whatever the defaults become
    # Login's budget, per client address (D-26): the same password guessing, by another door.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @sensitive_variables()
    def post(self, request):
        serializer = DeviceSignInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # 400 in DRF's shape, before any password check
        data = serializer.validated_data
        device_name = data["device_name"]

        def issue(user, account):
            # The third constraint: the hash authenticate() verified must still be the account's,
            # read under the row lock. If a change committed in between, decline: the ordinary
            # 401, nothing counted, nothing cleared, no token.
            if not fingerprint_is_current(password_fingerprint(user.password), account):
                return None
            now = timezone.now()
            delete_dead_tokens(account, now)
            if account.device_tokens.count() >= MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT:
                return Response(
                    {"detail": TOO_MANY_DEVICES_MESSAGE, "code": TOO_MANY_DEVICES_CODE},
                    status=status.HTTP_409_CONFLICT,
                )
            device, token = issue_device_token(user, device_name, now=now)
            return Response(
                {"token": token, "device": IssuedDeviceSerializer(device).data},
                status=status.HTTP_201_CREATED,
            )

        return LoginView.decide_credentials(
            request, data["email"], data["password"], on_match=issue
        )


class DeviceTokenRevokeView(APIView):
    """``POST /api/auth/device-token/revoke``: the phone signs itself out (C-02's design).

    A token and nothing else: a session is the 401 a request with no credentials gets. Deletes the
    calling token's own row, by ``request.auth``'s id; the body is never read, so an id in it changes
    nothing. ``204``. A request already in progress with the token finishes; the next one is the
    401.
    """

    authentication_classes = [DeviceTokenAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        DeviceToken.objects.filter(pk=request.auth.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DevicesView(APIView):
    """``GET /api/devices``: the caller's own device tokens, newest first, live and dead alike, each
    with ``valid``. A session, either role. Not paginated: the sign-in deletes dead tokens before it
    issues one, and issues none past the cap, so an account holds at most
    ``MAXIMUM_DEVICE_TOKENS_PER_ACCOUNT`` rows."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        tokens = (
            DeviceToken.objects.filter(user=request.user)
            .select_related("user")
            .order_by("-created_at", "pk")
        )
        return Response(DeviceSerializer(tokens, many=True, context={"now": timezone.now()}).data)


class DeviceView(APIView):
    """``DELETE /api/devices/{id}``: revoke one of the caller's own device tokens from the web app.
    A session, either role, CSRF-checked; throttled in ``devices``. Another user's id, and one that
    names nothing, are one 404. ``204``."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "devices"

    def delete(self, request, pk):
        deleted, _ = DeviceToken.objects.filter(pk=pk, user=request.user).delete()
        if not deleted:
            raise Http404(DEVICE_NOT_FOUND_MESSAGE)
        return Response(status=status.HTTP_204_NO_CONTENT)
