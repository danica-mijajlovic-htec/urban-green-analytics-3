from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.data_access.reference import ReferenceRepository, get_reference_repository
from api.schemas.common import Page, PageParams
from api.schemas.reference import CityResponse, NamedItemResponse, SensorTypeResponse
from api.services.pagination import list_page

router = APIRouter(tags=["Reference values"])

Repository = Annotated[ReferenceRepository, Depends(get_reference_repository)]
PageQuery = Annotated[PageParams, Query()]


@router.get("/cities", response_model=Page[CityResponse])
def list_cities(params: PageQuery, repository: Repository):
    # Cities a farm can be located in.
    return list_page(repository.list_cities, params)


@router.get("/infrastructure-types", response_model=Page[NamedItemResponse])
def list_infrastructure_types(params: PageQuery, repository: Repository):
    # Infrastructure types a farm can have.
    return list_page(repository.list_infrastructure_types, params)


@router.get("/growing-system-types", response_model=Page[NamedItemResponse])
def list_growing_system_types(params: PageQuery, repository: Repository):
    # Growing system types a farm can have.
    return list_page(repository.list_growing_system_types, params)


@router.get("/sensor-types", response_model=Page[SensorTypeResponse])
def list_sensor_types(params: PageQuery, repository: Repository):
    # Sensor types, with their unit and normal range.
    return list_page(repository.list_sensor_types, params)


@router.get("/crop-categories", response_model=Page[NamedItemResponse])
def list_crop_categories(params: PageQuery, repository: Repository):
    # Categories a crop can belong to.
    return list_page(repository.list_crop_categories, params)
