from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.data_access.reference import (
    ReferenceRepository,
    get_reference_repository,
)
from api.schemas.pagination import Page, PageParams
from api.schemas.reference import (
    CityResponse,
    LookupResponse,
    SensorTypeResponse,
)
from api.services import reference as service

router = APIRouter(tags=["reference"])

Repository = Annotated[ReferenceRepository, Depends(get_reference_repository)]
Pagination = Annotated[PageParams, Query()]


@router.get("/sensor-types")
def get_sensor_types(
    repository: Repository, page: Pagination
) -> Page[SensorTypeResponse]:
    return service.list_sensor_types(repository, page)


@router.get("/crop-categories")
def get_crop_categories(
    repository: Repository, page: Pagination
) -> Page[LookupResponse]:
    return service.list_crop_categories(repository, page)


@router.get("/infrastructure-types")
def get_infrastructure_types(
    repository: Repository, page: Pagination
) -> Page[LookupResponse]:
    return service.list_infrastructure_types(repository, page)


@router.get("/growing-system-types")
def get_growing_system_types(
    repository: Repository, page: Pagination
) -> Page[LookupResponse]:
    return service.list_growing_system_types(repository, page)


@router.get("/cities")
def get_cities(repository: Repository, page: Pagination) -> Page[CityResponse]:
    return service.list_cities(repository, page)
