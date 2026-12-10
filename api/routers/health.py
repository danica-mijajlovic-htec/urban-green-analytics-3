from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from api.schemas.health import HealthRead
from api.services.health import HealthService, get_health_service

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthRead,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthRead}},
)
def health(
    response: Response,
    service: Annotated[HealthService, Depends(get_health_service)],
) -> HealthRead:
    """Return 200 if the database is reachable, and 503 if it isn't."""
    result = service.check()
    if result.database == "down":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
