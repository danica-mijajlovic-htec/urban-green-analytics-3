from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.farm import FarmRepository, get_farm_repository
from api.schemas.farm import FarmCreate, FarmResponse, FarmUpdate
from api.schemas.pagination import Page, PageParams
from api.schemas.problem import CONFLICT, INVALID, NOT_FOUND
from api.services import farm as service

router = APIRouter(prefix="/farms", tags=["farms"])

Repository = Annotated[FarmRepository, Depends(get_farm_repository)]
Pagination = Annotated[PageParams, Query()]
CityFilter = Annotated[int | None, Query(gt=0, description="Only farms in this city.")]


@router.get("", responses=INVALID)
def list_farms(
    repository: Repository, page: Pagination, city_id: CityFilter = None
) -> Page[FarmResponse]:
    return service.list_farms(repository, page, city_id)


@router.get("/{farm_id}", responses=NOT_FOUND)
def get_farm(farm_id: int, repository: Repository) -> FarmResponse:
    return service.get_farm(repository, farm_id)


@router.post("", status_code=status.HTTP_201_CREATED, responses={**CONFLICT, **INVALID})
def create_farm(body: FarmCreate, repository: Repository) -> FarmResponse:
    return service.create_farm(repository, body)


@router.patch("/{farm_id}", responses={**NOT_FOUND, **CONFLICT, **INVALID})
def update_farm(farm_id: int, body: FarmUpdate, repository: Repository) -> FarmResponse:
    return service.update_farm(repository, farm_id, body)


@router.delete(
    "/{farm_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_farm(farm_id: int, repository: Repository) -> None:
    """Soft delete the farm and its sensors. Harvests stay."""
    service.delete_farm(repository, farm_id)
