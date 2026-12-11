from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from api.schemas.health import HealthResponse
from api.services.health import HealthService, get_health_service

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(service: Annotated[HealthService, Depends(get_health_service)]):
    if not service.is_database_up():
        raise HTTPException(status_code=503, detail="Database is not reachable")
    return HealthResponse(status="healthy")
