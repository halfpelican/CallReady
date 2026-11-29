"""Settings load from the environment, then backend/.env, then defaults."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.settings import ENV_FILE, Settings, get_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent


def write_env_file(directory: Path, content: str) -> Path:
    env_file = directory / ".env"
    env_file.write_text(content, encoding="utf-8")
    return env_file


def test_docs_are_disabled_by_default() -> None:
    assert Settings(_env_file=None).docs_enabled is False


def test_reads_prefixed_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CALLREADY_DOCS_ENABLED", "true")

    assert Settings(_env_file=None).docs_enabled is True


def test_ignores_unprefixed_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "true")

    assert Settings(_env_file=None).docs_enabled is False


def test_reads_env_file(tmp_path: Path) -> None:
    env_file = write_env_file(tmp_path, "CALLREADY_DOCS_ENABLED=true\n")

    assert Settings(_env_file=env_file).docs_enabled is True


def test_environment_variable_overrides_env_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = write_env_file(tmp_path, "CALLREADY_DOCS_ENABLED=true\n")
    monkeypatch.setenv("CALLREADY_DOCS_ENABLED", "false")

    assert Settings(_env_file=env_file).docs_enabled is False


def test_missing_env_file_falls_back_to_defaults(tmp_path: Path) -> None:
    assert Settings(_env_file=tmp_path / "does-not-exist.env").docs_enabled is False


def test_invalid_value_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CALLREADY_DOCS_ENABLED", "maybe")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_are_read_only() -> None:
    settings = Settings(_env_file=None)

    with pytest.raises(ValidationError):
        settings.docs_enabled = True


def test_env_file_is_anchored_to_backend_dir() -> None:
    assert ENV_FILE == BACKEND_DIR / ".env"


def test_get_settings_returns_one_cached_instance() -> None:
    assert get_settings() is get_settings()


def test_env_example_lists_exactly_the_settings_fields() -> None:
    """Keep the committed template in step with the Settings class."""
    example = BACKEND_DIR / ".env.example"
    keys = {
        line.split("=", 1)[0].strip()
        for line in example.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    expected = {f"CALLREADY_{name.upper()}" for name in Settings.model_fields}

    assert keys == expected
    # The template itself must also load as valid settings.
    Settings(_env_file=example)
