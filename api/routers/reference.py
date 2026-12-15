from typing import Annotated

from fastapi import APIRouter, Depends

from api.data_access.reference import ReferenceRepository, get_reference_repository
from api.models import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    QualityGrade,
    SensorType,
)
from api.pagination import PageParams, page_params
from api.schemas.common import Page
from api.schemas.reference import CityOut, ReferenceDetailOut, SensorTypeOut
from api.services import reference as reference_service

router = APIRouter(tags=["Reference values"])

Store = Annotated[ReferenceRepository, Depends(get_reference_repository)]
Pagination = Annotated[PageParams, Depends(page_params)]


@router.get("/cities", response_model=Page[CityOut], summary="List cities")
def list_cities(store: Store, page: Pagination):
    return reference_service.list_values(store, City, CityOut, page)


@router.get(
    "/infrastructure-types",
    response_model=Page[ReferenceDetailOut],
    summary="List infrastructure types",
)
def list_infrastructure_types(store: Store, page: Pagination):
    return reference_service.list_values(
        store, InfrastructureType, ReferenceDetailOut, page
    )


@router.get(
    "/growing-system-types",
    response_model=Page[ReferenceDetailOut],
    summary="List growing system types",
)
def list_growing_system_types(store: Store, page: Pagination):
    return reference_service.list_values(
        store, GrowingSystemType, ReferenceDetailOut, page
    )


@router.get(
    "/sensor-types",
    response_model=Page[SensorTypeOut],
    summary="List sensor types",
)
def list_sensor_types(store: Store, page: Pagination):
    return reference_service.list_values(store, SensorType, SensorTypeOut, page)


@router.get(
    "/crop-categories",
    response_model=Page[ReferenceDetailOut],
    summary="List crop categories",
)
def list_crop_categories(store: Store, page: Pagination):
    return reference_service.list_values(store, CropCategory, ReferenceDetailOut, page)


@router.get(
    "/quality-grades",
    response_model=Page[ReferenceDetailOut],
    summary="List quality grades",
)
def list_quality_grades(store: Store, page: Pagination):
    return reference_service.list_values(store, QualityGrade, ReferenceDetailOut, page)
