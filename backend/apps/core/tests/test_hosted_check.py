"""The hosted configuration's start-up check (CallReady S3-2a, CR-07; apps/core/checks.py).

With ``CALLREADY_HOSTED`` on, each unsafe value is its own Error, so ``manage.py check``, which the
server container's entrypoint runs before Waitress, exits non-zero and the container stops, and
``config/wsgi.py`` raises instead of handing any WSGI server an application. Off, the default, the
check reports nothing, so development and this suite are unchanged.

The database password is read from ``settings.DATABASES``, so the tests set it there with
``monkeypatch.setitem``, which puts it back afterwards; nothing here opens a connection.
"""

import importlib.util
import io
import re
from pathlib import Path
from urllib.parse import urlsplit

import django
import pytest
from django.conf import settings as django_settings
from django.core import checks
from django.core.checks.registry import registry
from django.core.exceptions import ImproperlyConfigured
from django.core.handlers.wsgi import WSGIHandler
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings

from apps.core.checks import (
    DEVELOPMENT_DATABASE_PASSWORD,
    EXAMPLE_SECRET_KEY,
    check_hosted_configuration,
)

BACKEND = Path(django_settings.BASE_DIR)

# A key Django's own deployment check would accept: 66 characters, 22 different ones.
STRONG_TEST_KEY = "hosted-check-test-key-" + "0123456789abcdefghijkl" * 2
A_HOSTED_PASSWORD = "a-password-made-for-this-test-only"

CLEAN = {
    "CALLREADY_HOSTED": True,
    "DEBUG": False,
    "SESSION_COOKIE_SECURE": True,
    "CSRF_COOKIE_SECURE": True,
    "SECRET_KEY": STRONG_TEST_KEY,
    "ALLOWED_HOSTS": ["callready.localhost"],
    "PUBLIC_BASE_URL": "https://callready.localhost:8443",
    # Closed, as config/settings.py leaves it unless the environment opens it (S3-3). Named here
    # because conftest.py's registration_open fixture opens it for every test.
    "REGISTRATION_OPEN": False,
}


@pytest.fixture
def hosted_password(monkeypatch):
    """The database password a hosted stack has: not the development one."""
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", A_HOSTED_PASSWORD)


def run_check(**changes):
    with override_settings(**{**CLEAN, **changes}):
        return check_hosted_configuration(None)


def ids(messages):
    return [message.id for message in messages]


def test_the_check_is_registered_under_the_hosted_tag():
    assert check_hosted_configuration in registry.registered_checks
    assert "hosted" in check_hosted_configuration.tags


def test_a_clean_hosted_configuration_passes(hosted_password):
    assert run_check() == []


def test_off_it_reports_nothing_whatever_the_values(monkeypatch):
    """Development and the suite: every unsafe value at once, and no message."""
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", DEVELOPMENT_DATABASE_PASSWORD)
    messages = run_check(
        CALLREADY_HOSTED=False,
        DEBUG=True,
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
        SECRET_KEY=EXAMPLE_SECRET_KEY,
        ALLOWED_HOSTS=["*"],
        PUBLIC_BASE_URL="http://127.0.0.1:8000",
        REGISTRATION_OPEN=True,
    )

    assert messages == []


def test_debug_on_is_refused(hosted_password):
    messages = run_check(DEBUG=True)

    assert ids(messages) == ["hosted.E001"]
    assert messages[0].level == checks.ERROR
    assert "DEBUG" in messages[0].msg


@pytest.mark.parametrize("name", ["SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE"])
def test_a_cookie_without_secure_is_refused(hosted_password, name):
    messages = run_check(**{name: False})

    assert ids(messages) == ["hosted.E002"]
    assert messages[0].level == checks.ERROR
    assert name in messages[0].msg


def test_both_cookies_without_secure_are_one_refusal_naming_both(hosted_password):
    messages = run_check(SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)

    assert ids(messages) == ["hosted.E002"]
    assert "SESSION_COOKIE_SECURE" in messages[0].msg and "CSRF_COOKIE_SECURE" in messages[0].msg


@pytest.mark.parametrize(
    "key",
    [
        pytest.param(EXAMPLE_SECRET_KEY, id="the-example-value"),
        pytest.param("x" * 10 + "abcdefghij" * 3 + "z" * 9, id="49-characters"),
        pytest.param("abcd" * 20, id="four-different-characters"),
        pytest.param("django-insecure-" + "0123456789abcdefghij" * 3, id="the-insecure-prefix"),
        pytest.param("", id="empty"),
    ],
)
def test_a_weak_secret_key_is_refused(hosted_password, key):
    messages = run_check(SECRET_KEY=key)

    assert ids(messages) == ["hosted.E003"]
    assert messages[0].level == checks.ERROR
    # The message never repeats the key.
    assert key == "" or key not in messages[0].msg


def test_a_key_of_exactly_fifty_characters_passes(hosted_password):
    assert run_check(SECRET_KEY="0123456789" * 5) == []


@pytest.mark.parametrize(
    "hosts",
    [
        pytest.param([], id="empty"),
        pytest.param(["*"], id="star"),
        pytest.param(["callready.localhost", "*"], id="a-name-and-star"),
    ],
)
def test_allowed_hosts_empty_or_holding_star_is_refused(hosted_password, hosts):
    messages = run_check(ALLOWED_HOSTS=hosts)

    assert ids(messages) == ["hosted.E004"]
    assert messages[0].level == checks.ERROR


def test_the_development_database_password_is_refused(monkeypatch):
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", DEVELOPMENT_DATABASE_PASSWORD)

    messages = run_check()

    assert ids(messages) == ["hosted.E005"]
    assert messages[0].level == checks.ERROR
    assert DEVELOPMENT_DATABASE_PASSWORD not in messages[0].msg


@pytest.mark.parametrize("address", ["http://callready.localhost:8443", "http://127.0.0.1:8000"])
def test_a_public_base_url_that_is_not_https_is_refused(hosted_password, address):
    messages = run_check(PUBLIC_BASE_URL=address)

    assert ids(messages) == ["hosted.E006"]
    assert messages[0].level == checks.ERROR


def test_registration_open_is_refused(hosted_password):
    """CallReady S3-3 (C-06, Benjamin's ruling 3 of 7 December 2026): with the hosted flag on, the
    check refuses registration open. deploy/compose.yml passes the server the whole of deploy/.env,
    so a REGISTRATION_OPEN set there would reach it; this is what refuses it, wherever the check runs
    (C-21's S3-5 item 8 records two deliberate ways to serve without it)."""
    messages = run_check(REGISTRATION_OPEN=True)

    assert ids(messages) == ["hosted.E007"]
    assert messages[0].level == checks.ERROR
    assert "REGISTRATION_OPEN" in messages[0].msg


def test_registration_closed_raises_no_error(hosted_password):
    assert run_check(REGISTRATION_OPEN=False) == []


@pytest.mark.parametrize("value", ["True", 1, None])
def test_a_setting_that_is_not_a_real_true_raises_no_error_because_the_route_stays_closed(hosted_password, value):
    """The check refuses exactly what opens the route: the route opens for a real True alone
    (apps/core/registration.py), so any other value leaves it closed and passes."""
    assert run_check(REGISTRATION_OPEN=value) == []


def test_every_unsafe_value_at_once_is_seven_refusals(monkeypatch):
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", DEVELOPMENT_DATABASE_PASSWORD)

    messages = run_check(
        DEBUG=True,
        SESSION_COOKIE_SECURE=False,
        SECRET_KEY=EXAMPLE_SECRET_KEY,
        ALLOWED_HOSTS=["*"],
        PUBLIC_BASE_URL="http://callready.localhost:8443",
        REGISTRATION_OPEN=True,
    )

    assert ids(messages) == [f"hosted.E00{number}" for number in range(1, 8)]


# --- What the container runs: manage.py check -----------------------------------------------------


def test_manage_py_check_refuses_an_unsafe_hosted_configuration(hosted_password):
    """The entrypoint's ``manage.py check`` raises SystemCheckError, which exits with status 1, so
    the container stops before Waitress starts."""
    with override_settings(**{**CLEAN, "DEBUG": True}), pytest.raises(SystemCheckError) as raised:
        call_command("check", tags=["hosted"], stdout=io.StringIO(), stderr=io.StringIO())

    assert "hosted.E001" in str(raised.value)


def test_manage_py_check_refuses_registration_open_in_the_hosted_configuration(hosted_password):
    with override_settings(**{**CLEAN, "REGISTRATION_OPEN": True}), pytest.raises(SystemCheckError) as raised:
        call_command("check", tags=["hosted"], stdout=io.StringIO(), stderr=io.StringIO())

    assert "hosted.E007" in str(raised.value)


def test_manage_py_check_passes_a_clean_hosted_configuration(hosted_password):
    output = io.StringIO()
    with override_settings(**CLEAN):
        call_command("check", tags=["hosted"], stdout=output, stderr=io.StringIO())

    assert "no issues" in output.getvalue()


# --- What every WSGI server runs: config/wsgi.py ----------------------------------------------------


def load_wsgi_module(monkeypatch):
    """``config/wsgi.py`` executed as a new module, as a WSGI server imports it. Django is already
    set up in the suite, so ``django.setup()`` is made a no-op for the load: run again it would
    reconfigure logging for the whole test process. Everything else in the file runs as written."""
    monkeypatch.setattr(django, "setup", lambda *args, **kwargs: None)
    spec = importlib.util.spec_from_file_location("wsgi_under_test", BACKEND / "config" / "wsgi.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_wsgi_application_refuses_to_load_an_unsafe_hosted_configuration(monkeypatch, hosted_password):
    """However Waitress is started (waitress-serve by any path, python -m waitress), it imports
    config.wsgi; with the flag on and an unsafe value the import raises and no application exists."""
    with override_settings(**{**CLEAN, "DEBUG": True}), pytest.raises(ImproperlyConfigured) as raised:
        load_wsgi_module(monkeypatch)

    assert "hosted.E001" in str(raised.value)
    assert "will not serve" in str(raised.value)


def test_the_wsgi_application_refuses_to_load_with_registration_open(monkeypatch, hosted_password):
    """CallReady S3-3: with the flag on and REGISTRATION_OPEN on, and nothing else unsafe, importing
    config.wsgi raises, so no WSGI server is handed an application that would register accounts."""
    with override_settings(**{**CLEAN, "REGISTRATION_OPEN": True}), pytest.raises(ImproperlyConfigured) as raised:
        load_wsgi_module(monkeypatch)

    assert "hosted.E007" in str(raised.value)
    assert "hosted.E001" not in str(raised.value)
    assert "will not serve" in str(raised.value)


def test_the_wsgi_application_names_every_refusal(monkeypatch):
    """All seven unsafe values at once: the exception names each of the seven refusals."""
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", DEVELOPMENT_DATABASE_PASSWORD)
    every_unsafe_value = {
        "DEBUG": True,
        "SESSION_COOKIE_SECURE": False,
        "SECRET_KEY": EXAMPLE_SECRET_KEY,
        "ALLOWED_HOSTS": ["*"],
        "PUBLIC_BASE_URL": "http://callready.localhost:8443",
        "REGISTRATION_OPEN": True,
    }
    with override_settings(**{**CLEAN, **every_unsafe_value}), pytest.raises(ImproperlyConfigured) as raised:
        load_wsgi_module(monkeypatch)

    for number in range(1, 8):
        assert f"hosted.E00{number}" in str(raised.value)


def test_the_wsgi_application_loads_a_clean_hosted_configuration(monkeypatch, hosted_password):
    with override_settings(**CLEAN):
        module = load_wsgi_module(monkeypatch)

    # Since S3-2c Django's handler is served inside the header check (config/wsgi.py).
    assert isinstance(module.application, module.RefuseUnreadableHeaders)
    assert isinstance(module.application.application, WSGIHandler)


def test_with_the_flag_off_the_wsgi_application_loads_as_before(monkeypatch):
    """Development and the suite: the flag off, unsafe values and all, and the application loads."""
    monkeypatch.setitem(django_settings.DATABASES["default"], "PASSWORD", DEVELOPMENT_DATABASE_PASSWORD)
    with override_settings(CALLREADY_HOSTED=False, DEBUG=True, SESSION_COOKIE_SECURE=False,
                           PUBLIC_BASE_URL="http://127.0.0.1:8000"):
        module = load_wsgi_module(monkeypatch)

    assert isinstance(module.application, module.RefuseUnreadableHeaders)
    assert isinstance(module.application.application, WSGIHandler)


# --- The two development values, held equal to where they are written ----------------------------


def test_the_example_secret_key_is_the_one_env_example_gives():
    example = (BACKEND / ".env.example").read_text(encoding="utf-8")
    match = re.search(r"^SECRET_KEY=(.*)$", example, re.MULTILINE)

    assert match is not None
    assert match.group(1) == EXAMPLE_SECRET_KEY


def test_the_development_password_is_the_one_the_development_database_has():
    compose = (BACKEND / "docker-compose.yml").read_text(encoding="utf-8")
    example = (BACKEND / ".env.example").read_text(encoding="utf-8")
    compose_password = re.search(r"^\s+POSTGRES_PASSWORD:\s*(\S+)\s*$", compose, re.MULTILINE)
    database_url = re.search(r"^DATABASE_URL=(\S+)$", example, re.MULTILINE)

    assert compose_password is not None and database_url is not None
    assert compose_password.group(1) == DEVELOPMENT_DATABASE_PASSWORD
    assert urlsplit(database_url.group(1)).password == DEVELOPMENT_DATABASE_PASSWORD
