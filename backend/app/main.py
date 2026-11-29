"""Application entry point.

`uvicorn app.main:app` serves the module-level `app`. Tests call
`create_app(settings)` to build an instance with settings of their choosing.

Privacy (docs/SPEC.md section 8): the service is stateless and must never log
request bodies, because they will contain resume text. Two things see every
request, so both are kept out:

- Middleware: none is installed.
- FastAPI's built-in OpenTelemetry instrumentation: on by default from FastAPI
  0.165, and not middleware. While it runs it holds each raw request body, and
  any validation errors with the submitted values, where an installed
  OpenTelemetry processor could read and export them. It does nothing today
  (no OpenTelemetry SDK is installed), but create_app turns off every part of
  it, so the rule does not depend on what happens to be installed.

tests/test_app.py fails if middleware is added or telemetry is switched back
on. Uvicorn's own access log records client address, method, path and status
only, never bodies.
"""

from fastapi import FastAPI
from fastapi.telemetry import TelemetryConfig

from app import __version__
from app.routers import health
from app.settings import Settings, get_settings

# Every FastAPI telemetry switch, off. The explicit auto_configure=False also
# overrides the FASTAPI_OTEL_AUTO_CONFIGURE environment variable, so no
# exporter can be switched on from the environment.
TELEMETRY_OFF: TelemetryConfig = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application from `settings` (default: the environment)."""
    settings = settings or get_settings()
    docs = settings.docs_enabled

    application = FastAPI(
        title="CallReady backend",
        version=__version__,
        telemetry=TELEMETRY_OFF,
        # With docs off, FastAPI serves none of its built-in documentation
        # routes, so the only routes are the ones registered below.
        openapi_url="/openapi.json" if docs else None,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
    )
    application.include_router(health.router)
    return application


app = create_app()
