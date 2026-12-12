from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from api.data_access.health import HealthRepository, get_health_repository
from api.schemas.health import HealthResponse
from api.services.health import check_health

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
def health(
    response: Response,
    repository: Annotated[HealthRepository, Depends(get_health_repository)],
):
    result = check_health(repository)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
