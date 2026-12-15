from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.farms import FarmRepository, get_farm_repository
from api.schemas.common import ErrorResponse, Page, PathId
from api.schemas.farms import FarmCreate, FarmListParams, FarmResponse, FarmUpdate
from api.services import farms

router = APIRouter(prefix="/farms", tags=["Farms"])

Store = Annotated[FarmRepository, Depends(get_farm_repository)]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Farm not found"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Farm name already exists"}}


@router.get("", response_model=Page[FarmResponse])
def list_farms(params: Annotated[FarmListParams, Query()], store: Store):
    # List farms, optionally only those in one city.
    return farms.list_farms(store, params)


@router.post(
    "",
    response_model=FarmResponse,
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT,
)
def create_farm(data: FarmCreate, request: Request, response: Response, store: Store):
    # Create a farm. Names stay unique even after a farm is deleted.
    farm = farms.create_farm(store, data)
    response.headers["Location"] = str(
        request.url_for("get_farm", farm_id=str(farm.id))
    )
    return farm


@router.get("/{farm_id}", response_model=FarmResponse, responses=NOT_FOUND)
def get_farm(farm_id: PathId, store: Store):
    # Get one farm, deleted farms return 404.
    return farms.get_farm(store, farm_id)


@router.patch(
    "/{farm_id}", response_model=FarmResponse, responses={**NOT_FOUND, **CONFLICT}
)
def update_farm(farm_id: PathId, data: FarmUpdate, store: Store):
    # Change the fields that are sent and keep the others.
    return farms.update_farm(store, farm_id, data)


@router.delete(
    "/{farm_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_farm(farm_id: PathId, store: Store):
    # Mark a farm and its sensors as deleted (its harvests are kept).
    farms.delete_farm(store, farm_id)
