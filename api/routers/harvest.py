from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.harvest import HarvestRepository, get_harvest_repository
from api.schemas.harvest import (
    HarvestCreate,
    HarvestFilters,
    HarvestResponse,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.schemas.problem import INVALID, NOT_FOUND
from api.services import harvest as service

router = APIRouter(prefix="/harvests", tags=["harvests"])

Repository = Annotated[HarvestRepository, Depends(get_harvest_repository)]


@router.get("", responses=INVALID)
def list_harvests(
    repository: Repository, filters: Annotated[HarvestFilters, Query()]
) -> Page[HarvestResponse]:
    return service.list_harvests(repository, filters)


@router.get("/{harvest_id}", responses=NOT_FOUND)
def get_harvest(harvest_id: int, repository: Repository) -> HarvestResponse:
    return service.get_harvest(repository, harvest_id)


@router.post("", status_code=status.HTTP_201_CREATED, responses=INVALID)
def create_harvest(body: HarvestCreate, repository: Repository) -> HarvestResponse:
    return service.create_harvest(repository, body)


@router.patch("/{harvest_id}", responses={**NOT_FOUND, **INVALID})
def update_harvest(
    harvest_id: int, body: HarvestUpdate, repository: Repository
) -> HarvestResponse:
    return service.update_harvest(repository, harvest_id, body)


@router.delete(
    "/{harvest_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_harvest(harvest_id: int, repository: Repository) -> None:
    service.delete_harvest(repository, harvest_id)
