"""Runtime settings, read from environment variables.

Every setting is a field on `Settings`. Its environment variable is the field
name in upper case with a `CALLREADY_` prefix, for example `docs_enabled` is
read from `CALLREADY_DOCS_ENABLED`.

Where a value comes from, highest priority first:

1. A real environment variable (your shell locally; the service config or
   Secret Manager on Cloud Run).
2. `backend/.env`, an optional, untracked file for local development. It is
   excluded from the Docker image, so it never applies in the cloud.
3. The default declared on the field.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchored to backend/ so the same file is found whatever directory the
# server or the tests are started from.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Validated, read-only configuration for one running instance."""

    model_config = SettingsConfigDict(
        env_prefix="CALLREADY_",
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        # Unrelated keys in a shared .env file are ignored rather than fatal.
        extra="ignore",
        # Settings are fixed once loaded; nothing may change them at runtime.
        frozen=True,
    )

    docs_enabled: bool = False
    """Serve /docs, /redoc and /openapi.json. Off unless explicitly enabled."""


@lru_cache
def get_settings() -> Settings:
    """Load settings once per process and reuse them.

    Also usable as a FastAPI dependency, which tests can override.
    """
    return Settings()
