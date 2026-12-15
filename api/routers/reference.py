from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.data_access.reference import ReferenceRepository
from api.db import get_session
from api.schemas.common import PaginatedResponse, PaginationParams
from api.schemas.errors import ErrorResponse
from api.schemas.reference import (
    CityResponse,
    CropCategoryResponse,
    GrowingSystemTypeResponse,
    InfrastructureTypeResponse,
    SensorTypeResponse,
)
from api.services import reference
from api.services.reference import ReferenceStore

router = APIRouter(
    tags=["Reference data"],
    responses={
        422: {
            "model": ErrorResponse,
            "description": "Invalid request parameters",
        },
        500: {
            "model": ErrorResponse,
            "description": "Internal server error",
        },
    },
)


def get_reference_store(
    session: Annotated[Session, Depends(get_session)],
) -> ReferenceStore:
    """Provide a reference data repository."""
    return ReferenceRepository(session)


Store = Annotated[ReferenceStore, Depends(get_reference_store)]
Pagination = Annotated[PaginationParams, Query()]


@router.get("/cities", summary="List available cities")
def list_cities(
    pagination: Pagination,
    store: Store,
) -> PaginatedResponse[CityResponse]:
    return reference.list_cities(store, pagination)


@router.get(
    "/infrastructure-types",
    summary="List infrastructure types",
)
def list_infrastructure_types(
    pagination: Pagination,
    store: Store,
) -> PaginatedResponse[InfrastructureTypeResponse]:
    return reference.list_infrastructure_types(store, pagination)


@router.get(
    "/growing-system-types",
    summary="List growing system types",
)
def list_growing_system_types(
    pagination: Pagination,
    store: Store,
) -> PaginatedResponse[GrowingSystemTypeResponse]:
    return reference.list_growing_system_types(store, pagination)


@router.get("/sensor-types", summary="List sensor types")
def list_sensor_types(
    pagination: Pagination,
    store: Store,
) -> PaginatedResponse[SensorTypeResponse]:
    return reference.list_sensor_types(store, pagination)


@router.get("/crop-categories", summary="List crop categories")
def list_crop_categories(
    pagination: Pagination,
    store: Store,
) -> PaginatedResponse[CropCategoryResponse]:
    return reference.list_crop_categories(store, pagination)
