"""HTTP side of the health check."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from api.dependencies import get_health_service
from api.schemas.health import HealthResponse
from api.services.health import HealthService

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
    summary="Report whether the API can reach the database",
)
def health(
    response: Response,
    service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthResponse:
    """Return 200 if the database answers and 503 if it does not."""
    report = service.check()
    if report.database_up:
        return HealthResponse(status="ok", database="up")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="unavailable", database="down")
