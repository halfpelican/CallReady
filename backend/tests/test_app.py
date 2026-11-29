"""App-level guarantees: the documented API, the docs switch and the privacy tripwires."""

import pytest
from fastapi import FastAPI
from fastapi.telemetry import get_telemetry_data
from fastapi.testclient import TestClient
from opentelemetry import _logs, metrics, trace

from app.main import create_app
from app.settings import Settings

DOC_PATHS = ["/docs", "/redoc", "/openapi.json"]
TELEMETRY_SWITCHES = ["tracing", "metrics", "logs", "operation_spans", "auto_configure"]


def test_only_health_is_in_the_openapi_schema(settings: Settings) -> None:
    """Spec section 7 lists the endpoints; /health is the only one built so far.

    Checks the paths in FastAPI's generated OpenAPI schema, which lists every
    route included in the schema. A route registered with
    `include_in_schema=False` would not appear, so this does not prove nothing
    else is served. FastAPI's own docs routes are covered by the 404 tests
    below. (`app.routes` is not walked instead because its structure is
    internal to FastAPI: since 0.165 an included router appears there as one
    opaque entry.)
    Update this set when a ticket adds an endpoint from the spec.
    """
    assert set(create_app(settings).openapi()["paths"]) == {"/health"}


@pytest.mark.parametrize("path", DOC_PATHS)
def test_docs_are_not_served_by_default(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", DOC_PATHS)
def test_docs_are_served_when_enabled(path: str) -> None:
    application = create_app(Settings(_env_file=None, docs_enabled=True))

    with TestClient(application) as test_client:
        assert test_client.get(path).status_code == 200


def test_served_schema_documents_health_response_model() -> None:
    """The Pydantic response model is part of the published API contract."""
    application = create_app(Settings(_env_file=None, docs_enabled=True))

    with TestClient(application) as test_client:
        schema = test_client.get("/openapi.json").json()

    assert set(schema["paths"]) == {"/health"}
    ok_response = schema["paths"]["/health"]["get"]["responses"]["200"]
    assert ok_response["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/HealthResponse"
    }


def test_no_middleware_is_installed(settings: Settings) -> None:
    """Privacy tripwire (spec section 8): request bodies are never logged.

    Middleware sees every request, so it is the easiest place to leak resume
    text into logs by accident. Adding any middleware must be a deliberate
    decision: update this test, and show in review that it never reads or
    logs request bodies.
    """
    assert create_app(settings).user_middleware == []


class _SilentTracerProvider(trace.TracerProvider):
    """A provider FastAPI treats as configured; its tracer records nothing."""

    def get_tracer(
        self,
        instrumenting_module_name: str,
        instrumenting_library_version: str | None = None,
        schema_url: str | None = None,
        attributes: object = None,
    ) -> trace.Tracer:
        return trace.NoOpTracer()


class _SilentMeterProvider(metrics.MeterProvider):
    """A provider FastAPI treats as configured; its meter records nothing."""

    def get_meter(
        self,
        name: str,
        version: str | None = None,
        schema_url: str | None = None,
        attributes: object = None,
    ) -> metrics.Meter:
        return metrics.NoOpMeter(name, version=version, schema_url=schema_url)


class _SilentLoggerProvider(_logs.LoggerProvider):
    """A provider FastAPI treats as configured; its logger records nothing."""

    def get_logger(
        self,
        name: str,
        version: str | None = None,
        schema_url: str | None = None,
        attributes: object = None,
    ) -> _logs.Logger:
        return _logs.NoOpLogger(name, version=version, schema_url=schema_url)


@pytest.fixture
def otel_looks_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make OpenTelemetry look configured, as it would once an SDK is set up.

    FastAPI instruments a request only when it finds configured providers, and
    none is installed here, so without this its telemetry would stay idle even
    if it were switched on. FastAPI ignores the API's default and no-op
    providers, so the providers above are installed instead: FastAPI treats
    them as configured, but they hand out the API's no-op tracer, meter and
    logger, so nothing is recorded or exported and no SDK is needed.
    """
    monkeypatch.delenv("FASTAPI_OTEL_AUTO_CONFIGURE", raising=False)
    monkeypatch.setattr(trace, "get_tracer_provider", _SilentTracerProvider)
    monkeypatch.setattr(metrics, "get_meter_provider", _SilentMeterProvider)
    monkeypatch.setattr(_logs, "get_logger_provider", _SilentLoggerProvider)


def request_saw_fastapi_telemetry(application: FastAPI) -> bool:
    """Send one request through `application`; was FastAPI telemetry active for it?"""

    @application.get("/telemetry-probe")
    async def telemetry_probe() -> dict[str, bool]:
        return {"active": get_telemetry_data() is not None}

    with TestClient(application) as test_client:
        return test_client.get("/telemetry-probe").json()["active"]


@pytest.mark.usefixtures("otel_looks_configured")
def test_fastapi_telemetry_does_not_see_requests(settings: Settings) -> None:
    """Privacy tripwire (spec section 8): FastAPI's built-in telemetry stays off.

    It is on by default and is not middleware, so the test above cannot see
    it. While active it holds each raw request body, and validation errors
    with the submitted values, where an installed OpenTelemetry processor
    could export them. create_app switches it off.
    """
    assert request_saw_fastapi_telemetry(create_app(settings)) is False


@pytest.mark.parametrize("channel", ["tracing", "metrics", "logs"])
@pytest.mark.usefixtures("otel_looks_configured")
def test_telemetry_probe_detects_each_channel(channel: str) -> None:
    """Control: switching any one channel back on is visible to the probe."""
    config = dict.fromkeys(TELEMETRY_SWITCHES, False)
    config[channel] = True

    assert request_saw_fastapi_telemetry(FastAPI(telemetry=config, openapi_url=None)) is True


def test_every_telemetry_switch_is_off(settings: Settings) -> None:
    """All five switches are off, including the two the probe cannot observe.

    `operation_spans` and `auto_configure` have no visible effect while the
    three channels are off, so only the config shows them. FastAPI has no
    public getter for it, so this reads the private `_telemetry` attribute. If
    an upgrade renames it, rewrite the test against the new API, do not drop it.
    """
    telemetry = create_app(settings)._telemetry

    assert {switch: telemetry[switch] for switch in TELEMETRY_SWITCHES} == dict.fromkeys(
        TELEMETRY_SWITCHES, False
    )
