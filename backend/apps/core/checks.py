"""Start-up check: the hosted configuration refuses to start on an unsafe value (CallReady S3-2a).

CR-07 serves the platform over HTTPS from the Compose stack in ``deploy/``. ``CALLREADY_HOSTED``
(``config/settings.py``, from the environment, off by default) says a process serves that
configuration. When it is on, each of these is an Error, and Django refuses to run the command:

- **hosted.E001: ``DEBUG`` on.** A traceback page would show settings and code to anyone who can
  reach the server. C-16 gave S3-2 this check, when the measurement tool that used to watch for it
  left the tree.
- **hosted.E002: ``SESSION_COOKIE_SECURE`` or ``CSRF_COOKIE_SECURE`` off.** The session cookie is
  the credential (D-21); behind HTTPS it must never be sent over plain HTTP.
- **hosted.E003: a weak ``SECRET_KEY``.** The value ``backend/.env.example`` gives, or one Django's
  own deployment check calls weak: shorter than 50 characters, fewer than 5 distinct characters, or
  starting ``django-insecure-``. The key signs sessions and password-reset links.
- **hosted.E004: ``ALLOWED_HOSTS`` empty or holding ``*``.** ``*`` lets any ``Host`` header through.
  Empty would refuse every request, and is refused here so the mistake is found at start-up.
- **hosted.E005: the development database password.** ``kmp``, which ``docker-compose.yml`` and
  ``.env.example`` give the development database.
- **hosted.E006: ``PUBLIC_BASE_URL`` not https.** Reset links are built from it alone (D-137), so
  each would point at plain HTTP.
- **hosted.E007: ``REGISTRATION_OPEN`` on** (CallReady S3-3; C-06; Benjamin's ruling 3 of
  7 December 2026). C-06 decides that registration is closed in every deployment reachable from
  the internet. The setting is off unless the environment opens it (``config/settings.py``), and
  ``deploy/compose.yml`` never passes it, but the server's ``env_file`` passes it the whole of
  ``deploy/.env``, so a line there that opens it would reach the server. This refuses that. It reads the setting through
  ``apps/core/registration.py``, as the register route does, so it refuses exactly when the route
  would be open.

Off, the default for development, the test suite and the loopback alpha, it reports nothing.
``deploy/compose.yml`` writes ``CALLREADY_HOSTED: "True"`` and ``DEBUG: "False"`` into the server's
environment itself, so nothing in ``deploy/.env`` can turn the check off.

**Who runs it, three times over.**

- **Django,** before ``migrate``, ``createsuperuser``, ``load_demo_data`` and every other command
  that keeps Django's default ``requires_system_checks``. ``check`` runs them itself, and ``test``
  runs them through its test runner. ``shell``, ``dbshell`` and ``changepassword`` run none (each
  read in Django 5.2.17 at S3-2a).
- **``config/wsgi.py``,** which calls ``refuse_to_serve_an_unsafe_hosted_configuration`` below once
  the application is built, when the flag is on. Waitress itself runs no check, so this is what
  stops every way of serving ``config.wsgi:application``: ``waitress-serve`` by any path,
  ``python -m waitress``, or any other WSGI server.
- **The server container's entrypoint,** ``deploy/server-entrypoint.sh``, which runs
  ``manage.py check`` before Waitress, for a readable list of every warning and error first.
"""

from urllib.parse import urlsplit

from django.conf import settings
from django.core import checks
from django.core.checks.security.base import (
    SECRET_KEY_INSECURE_PREFIX,
    SECRET_KEY_MIN_LENGTH,
    SECRET_KEY_MIN_UNIQUE_CHARACTERS,
)
from django.core.exceptions import ImproperlyConfigured

from apps.core.registration import registration_is_open

# The SECRET_KEY backend/.env.example gives. apps/core/tests/test_hosted_check.py holds the two equal.
EXAMPLE_SECRET_KEY = "change-me-dev-only"
# The development database's password: POSTGRES_PASSWORD in docker-compose.yml, and the password
# in .env.example's DATABASE_URL. The same test holds the three equal.
DEVELOPMENT_DATABASE_PASSWORD = "kmp"

HOSTED_HINT = "CALLREADY_HOSTED is on. deploy/.env.example explains each value of the hosted configuration."


def _weak_secret_key() -> bool:
    """The example value, or weak by Django's own measure (security.W009's three tests). Django
    refuses to give out an empty SECRET_KEY at all, with ImproperlyConfigured, and W009 counts
    that as weak; so does this."""
    try:
        key = settings.SECRET_KEY
    except (ImproperlyConfigured, AttributeError):
        return True
    return (
        key == EXAMPLE_SECRET_KEY
        or len(key) < SECRET_KEY_MIN_LENGTH
        or len(set(key)) < SECRET_KEY_MIN_UNIQUE_CHARACTERS
        or key.startswith(SECRET_KEY_INSECURE_PREFIX)
    )


@checks.register("hosted")
def check_hosted_configuration(app_configs, **kwargs):
    """The seven refusals above, each its own Error, when CALLREADY_HOSTED is on."""
    if not getattr(settings, "CALLREADY_HOSTED", False):
        return []
    errors = []
    if settings.DEBUG:
        errors.append(
            checks.Error("DEBUG is on in the hosted configuration.", hint=HOSTED_HINT, id="hosted.E001")
        )
    insecure = [
        name for name in ("SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE") if not getattr(settings, name)
    ]
    if insecure:
        errors.append(
            checks.Error(
                f"{' and '.join(insecure)} {'is' if len(insecure) == 1 else 'are'} off in the hosted "
                f"configuration: the cookie would also be sent over plain HTTP.",
                hint=HOSTED_HINT,
                id="hosted.E002",
            )
        )
    if _weak_secret_key():
        errors.append(
            checks.Error(
                f"SECRET_KEY is the example value or weak: it must be at least {SECRET_KEY_MIN_LENGTH} "
                f"characters, of at least {SECRET_KEY_MIN_UNIQUE_CHARACTERS} different ones, and not "
                f"start {SECRET_KEY_INSECURE_PREFIX!r}.",
                hint=HOSTED_HINT,
                id="hosted.E003",
            )
        )
    hosts = list(settings.ALLOWED_HOSTS)
    if not hosts or "*" in hosts:
        errors.append(
            checks.Error(
                "ALLOWED_HOSTS is empty or holds '*' in the hosted configuration. It names the "
                "proxy's site name, and nothing broader.",
                hint=HOSTED_HINT,
                id="hosted.E004",
            )
        )
    if settings.DATABASES.get("default", {}).get("PASSWORD") == DEVELOPMENT_DATABASE_PASSWORD:
        errors.append(
            checks.Error(
                "The database password is the development database's in the hosted configuration.",
                hint=HOSTED_HINT,
                id="hosted.E005",
            )
        )
    if urlsplit(settings.PUBLIC_BASE_URL).scheme != "https":
        errors.append(
            checks.Error(
                "PUBLIC_BASE_URL is not an https:// address in the hosted configuration, so every "
                "password-reset link would point at plain HTTP.",
                hint=HOSTED_HINT,
                id="hosted.E006",
            )
        )
    if registration_is_open():
        errors.append(
            checks.Error(
                "REGISTRATION_OPEN is on in the hosted configuration, so anyone who reaches the server "
                "could create an account. Registration stays closed here (C-06): leave "
                "REGISTRATION_OPEN out of deploy/.env.",
                hint=HOSTED_HINT,
                id="hosted.E007",
            )
        )
    return errors


def refuse_to_serve_an_unsafe_hosted_configuration() -> None:
    """Raise ImproperlyConfigured, naming each Error, when the ``hosted`` checks report one.

    ``config/wsgi.py`` calls this once the application is built, when ``CALLREADY_HOSTED`` is on, so
    a WSGI server that imports ``config.wsgi:application`` gets the exception instead of an
    application, and serves nothing. It runs the ``hosted`` tag only: the provider's and the
    database's checks stay warnings for ``manage.py check`` to report. SILENCED_SYSTEM_CHECKS does
    not silence anything here.
    """
    errors = [message for message in checks.run_checks(tags=["hosted"]) if message.is_serious()]
    if errors:
        raise ImproperlyConfigured(
            "The hosted configuration is unsafe, so the server will not serve (CALLREADY_HOSTED is "
            "on):\n" + "\n".join(str(error) for error in errors)
        )
