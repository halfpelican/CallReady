"""Response model for GET /health."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """The service is up and able to answer requests."""

    status: Literal["ok"]
    version: str
