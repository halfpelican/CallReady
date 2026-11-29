"""GET /health."""

from fastapi.testclient import TestClient

from app import __version__
from app.main import app as asgi_app
from app.models.health import HealthResponse


def test_health_returns_ok_and_version(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok", "version": __version__}


def test_health_body_matches_response_model(client: TestClient) -> None:
    body = HealthResponse.model_validate(client.get("/health").json())

    assert body.status == "ok"


def test_health_only_accepts_get(client: TestClient) -> None:
    assert client.post("/health").status_code == 405


def test_module_level_app_serves_health() -> None:
    """`uvicorn app.main:app` serves this object, so check it directly."""
    with TestClient(asgi_app) as test_client:
        assert test_client.get("/health").status_code == 200
