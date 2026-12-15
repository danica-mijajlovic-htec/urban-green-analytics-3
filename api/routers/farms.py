from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.farms import FarmRepository, get_farm_repository
from api.pagination import PageParams, page_params
from api.schemas.common import ErrorResponse, Page
from api.schemas.farms import FarmCreate, FarmFilters, FarmOut, FarmUpdate
from api.services import farms as farm_service

router = APIRouter(prefix="/farms", tags=["Farms"])

Store = Annotated[FarmRepository, Depends(get_farm_repository)]

_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Farm not found or deleted"}}
_INVALID = {
    422: {
        "model": ErrorResponse,
        "description": "Invalid input, or a city or type that does not exist",
    }
}
_CONFLICT = {409: {"model": ErrorResponse, "description": "The farm name is taken"}}


@router.get("", response_model=Page[FarmOut], summary="List farms")
def list_farms(
    store: Store,
    page: Annotated[PageParams, Depends(page_params)],
    name: Annotated[
        str | None, Query(description="Part of the name, case-insensitive")
    ] = None,
    city_id: Annotated[int | None, Query(gt=0)] = None,
    infrastructure_type_id: Annotated[int | None, Query(gt=0)] = None,
    growing_system_type_id: Annotated[int | None, Query(gt=0)] = None,
):
    filters = FarmFilters(
        name=name,
        city_id=city_id,
        infrastructure_type_id=infrastructure_type_id,
        growing_system_type_id=growing_system_type_id,
    )
    return farm_service.list_farms(store, filters, page)


@router.post(
    "",
    response_model=FarmOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a farm",
    responses={**_INVALID, **_CONFLICT},
)
def create_farm(store: Store, data: FarmCreate):
    return farm_service.create_farm(store, data)


@router.get(
    "/{farm_id}", response_model=FarmOut, summary="Get a farm", responses=_NOT_FOUND
)
def get_farm(store: Store, farm_id: int):
    return farm_service.get_farm(store, farm_id)


@router.patch(
    "/{farm_id}",
    response_model=FarmOut,
    summary="Update a farm",
    description="Send only the fields that should change",
    responses={**_NOT_FOUND, **_CONFLICT, **_INVALID},
)
def update_farm(store: Store, farm_id: int, data: FarmUpdate):
    return farm_service.update_farm(store, farm_id, data)


@router.delete(
    "/{farm_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a farm",
    description=(
        "Marks the farm and all of its sensors as deleted"
        "Harvests of the farm are kept as historical records"
    ),
    responses=_NOT_FOUND,
)
def delete_farm(store: Store, farm_id: int):
    farm_service.delete_farm(store, farm_id)
