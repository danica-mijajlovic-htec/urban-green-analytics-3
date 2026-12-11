"""Response bodies of the health endpoint."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """What the health endpoint reports."""

    status: Literal["ok", "unavailable"]
    database: Literal["up", "down"]
