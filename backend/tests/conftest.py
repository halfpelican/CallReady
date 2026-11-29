"""Shared fixtures.

Tests build their own app from explicit settings, so a developer's shell
variables or local backend/.env never change the result. Everything runs in
process through TestClient; no test opens a network connection.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings, get_settings


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Remove CALLREADY_* variables and the settings cache for every test."""
    for name in list(os.environ):
        if name.upper().startswith("CALLREADY_"):
            monkeypatch.delenv(name)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    """Default settings, ignoring any local backend/.env file."""
    return Settings(_env_file=None)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """A test client for an app built from the default settings."""
    with TestClient(create_app(settings)) as test_client:
        yield test_client
