"""GET /health: a cheap liveness check for smoke tests and uptime probes."""

from fastapi import APIRouter

from app import __version__
from app.models.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
async def health() -> HealthResponse:
    """Report that the service is running, and which version it is."""
    return HealthResponse(status="ok", version=__version__)
