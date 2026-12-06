"""Project middleware.

``NeverCacheApiMiddleware`` marks every ``/api/`` response never-cache (docs/decisions.md D-76).
``AllowWithoutOptionsMiddleware`` takes OPTIONS out of every ``/api/`` response's ``Allow`` header
(CallReady S3-2c). ``SessionMiddleware`` is Django's, except that a cookie naming no live session
writes no row, and a cookie that cannot be a session key is never looked up (CallReady S3-2b; C-02,
the S3-2 row).
"""

from django.conf import settings
from django.contrib.sessions.backends.base import VALID_KEY_CHARS
from django.contrib.sessions.middleware import SessionMiddleware as DjangoSessionMiddleware
from django.utils.cache import add_never_cache_headers

# Everything the platform serves lives under this prefix (config/urls.py).
API_PATH_PREFIX = "/api/"

# The shape of every key the database session engine makes: Django 5.2's
# SessionBase._get_new_session_key is ``get_random_string(32, VALID_KEY_CHARS)``, and VALID_KEY_CHARS
# is the lower-case ASCII letters and the digits. Another engine's keys may have another shape, so a
# test pins SESSION_ENGINE to the database engine and checks a key it makes against these two.
SESSION_KEY_LENGTH = 32
SESSION_KEY_CHARACTERS = frozenset(VALID_KEY_CHARS)


def could_be_a_session_key(value: str) -> bool:
    """Whether ``value`` has the shape of a key the database session engine makes."""
    return len(value) == SESSION_KEY_LENGTH and all(
        character in SESSION_KEY_CHARACTERS for character in value
    )


class NeverCacheApiMiddleware:
    """Apply ``add_never_cache_headers`` to every response under ``/api/``, whatever its status.

    That sets ``Cache-Control: max-age=0, no-cache, no-store, must-revalidate, private`` and an
    ``Expires`` header. Django's function, not a hand-built header string, for the reason D-75
    uses ``FileResponse`` rather than a hand-built ``Content-Disposition``.

    **Why every API response (D-76).** The detail route returns a document's whole extracted
    text (D-73), the ask and search routes return text drawn from documents, and the download
    returns the original (D-75). ``no-store`` keeps those out of a browser's disk cache on a
    shared machine and out of any proxy a deployment puts in front. The 401s, 403s and 404s
    are marked too, so a cached error can never stand in for a later answer.

    **Matched on ``path_info``**, the path the URL conf resolves, so the test agrees with
    ``config/urls.py`` about what "under /api/" means even if a deployment mounts the site
    under a script prefix, where ``request.path`` would carry the prefix and match nothing.

    **Nothing outside /api/ is touched**, so the single-page app's pages and assets stay
    cacheable once Stage 5 item 9 serves them.

    First in ``MIDDLEWARE``, so it is the outermost layer and sees every response: DRF's 401
    and 403, CSRF's 403, the URL resolver's 404 from ``handler404``, a 500, and any response
    another middleware returns early.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith(API_PATH_PREFIX):
            add_never_cache_headers(response)
        return response


class AllowWithoutOptionsMiddleware:
    """Remove OPTIONS from the ``Allow`` header of every response under ``/api/`` (CallReady S3-2c).

    **Why.** Since S3-2c every DRF view answers OPTIONS with 405 once the caller has passed the
    route's authentication, permission and throttle checks, whose 401, 403 or 429 come first, as for
    any method (``DEFAULT_METADATA_CLASS`` is ``None`` in ``config/settings.py``). DRF still sets
    ``Allow`` on every response a view returns, from ``APIView.allowed_methods``, which lists every
    method the view has a handler for, and ``APIView`` itself defines ``options()``. So without this
    the 405 for OPTIONS named OPTIONS among the methods allowed, and so did every other reply a view
    returned.

    **What it changes.** Only a response that has an ``Allow`` header, only under ``/api/`` (matched
    on ``path_info``, as ``NeverCacheApiMiddleware`` matches it), and only the OPTIONS entry, matched
    without regard to case. The other methods keep their order: ``POST, OPTIONS`` becomes ``POST``,
    ``GET, HEAD, OPTIONS`` becomes ``GET, HEAD``. ``/api/sync`` names its methods itself
    (``http_method_names = ["get"]``) and already answered ``Allow: GET``, which passes unchanged.

    **Nothing outside /api/ is touched.** The single-page app's catch-all answers its own 405 with
    ``Allow: GET, HEAD`` (``require_safe``), and WhiteNoise answers OPTIONS on a built file the same
    way (``whitenoise.responders.NOT_ALLOWED_RESPONSE``); neither lists OPTIONS, and both keep their
    header as it is.

    Third in ``MIDDLEWARE``, below ``NeverCacheApiMiddleware`` and ``ReleaseSyncSlotsMiddleware``,
    which set no ``Allow`` header and return no response of their own, so it sees every response
    Django makes for an ``/api/`` request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith(API_PATH_PREFIX) and response.has_header("Allow"):
            response["Allow"] = without_options(response["Allow"])
        return response


def without_options(allow: str) -> str:
    """``allow``, an ``Allow`` header's value, with any OPTIONS entry removed and the rest kept in
    order, joined as DRF joins them (``", "``)."""
    methods = [method.strip() for method in allow.split(",")]
    return ", ".join(method for method in methods if method and method.upper() != "OPTIONS")


class SessionMiddleware(DjangoSessionMiddleware):
    """Django's session middleware, with two changes (CallReady S3-2b; C-02, the S3-2 row). In
    ``MIDDLEWARE`` in place of Django's own.

    **What Django does.** With ``SESSION_SAVE_EVERY_REQUEST`` on, ``process_response`` saves any
    session it does not judge empty, and it judges a session by its key alone until something has
    loaded it: a cookie holding a key of 8 characters or more is "not empty". A route that loads the
    session (every session-authenticated route does, to find the user) finds no row for a made-up,
    expired or signed-out key, is left with no key and no data, and the cookie is deleted. A route
    that never loads it (the device sign-in, the token routes, the web app's page route, an
    unmatched path) reaches ``process_response`` with the key unread, so it is judged not empty.
    Reading its expiry then loads it, finds nothing and drops the key, and the save that follows
    creates a new, empty, signed-out row under a new key, which the reply's cookie carries. No
    sign-in and no rate limit stood in front of that row.

    **First change: a cookie that cannot be a key is no session.** ``process_request`` reads the
    cookie as Django does, and treats a value that does not have the shape of a key the database
    engine makes (``could_be_a_session_key``: 32 characters, each a lower-case ASCII letter or a
    digit) as no cookie at all: no query, and the cookie is deleted. Django's own check stops only
    at a value under 8 characters. Without this a value holding a NUL, which Django's cookie parser
    makes from ``\\000`` inside a quoted cookie, reached the database lookup, psycopg refused it with
    a ``DataError``, and Django answered 500 and logged a traceback, on any route and with no
    credentials (``security-reviewer``, S3-2b).

    **Second change: a cookie naming no live session writes no row.** Before Django's own
    ``process_response`` decides, the session a well-shaped cookie names is loaded, whatever route
    answered. A cookie naming no live session then leaves it with no key and no data, so Django's
    next step is the one every session-authenticated route already took: it deletes the cookie and
    saves nothing.

    **Nothing else moves.**

    - A live session is loaded as Django's own ``process_response`` would have loaded it, and is
      saved as before, sliding its expiry on every request. The same goes for a session a view has
      written to: signing in, signing out, a change of password.
    - A request with no session cookie is not touched: no query, as before. The phone sends none.
    - A 5xx reply is left to Django, which saves nothing on one. A well-shaped cookie naming no
      live session is then left as it was, not deleted; a cookie that cannot be a key is deleted.

    **What a request costs the session middleware now:** with no cookie, or with one that cannot be
    a key, no query; with a well-shaped cookie naming no live session, one query, the read of the
    row it names, and a reply that deletes the cookie. Before, that last cost that read, a second
    read to check the new key was unused, and the insert of the new row.
    """

    def process_request(self, request):
        session_key = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
        if session_key is not None and not could_be_a_session_key(session_key):
            session_key = None
        request.session = self.SessionStore(session_key)

    def process_response(self, request, response):
        session = getattr(request, "session", None)
        if (
            session is not None
            and settings.SESSION_COOKIE_NAME in request.COOKIES
            and response.status_code < 500
        ):
            # Loads the row the cookie names, if it has not been loaded and the cookie could be a
            # key; a key naming no live row is cleared by the load itself (SessionStore.load).
            session.keys()
        return super().process_response(request, response)
