from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.crop import CropRepository, get_crop_repository
from api.schemas.crop import CropCreate, CropResponse, CropUpdate
from api.schemas.pagination import Page, PageParams
from api.schemas.problem import CONFLICT, INVALID, NOT_FOUND
from api.services import crop as service

router = APIRouter(prefix="/crops", tags=["crops"])

Repository = Annotated[CropRepository, Depends(get_crop_repository)]
Pagination = Annotated[PageParams, Query()]
CategoryFilter = Annotated[
    str | None, Query(description="Only crops in this category.")
]


@router.get("", responses=INVALID)
def list_crops(
    repository: Repository, page: Pagination, category: CategoryFilter = None
) -> Page[CropResponse]:
    return service.list_crops(repository, page, category)


@router.get("/{crop_id}", responses=NOT_FOUND)
def get_crop(crop_id: int, repository: Repository) -> CropResponse:
    return service.get_crop(repository, crop_id)


@router.post("", status_code=status.HTTP_201_CREATED, responses={**CONFLICT, **INVALID})
def create_crop(body: CropCreate, repository: Repository) -> CropResponse:
    return service.create_crop(repository, body)


@router.patch("/{crop_id}", responses={**NOT_FOUND, **CONFLICT, **INVALID})
def update_crop(crop_id: int, body: CropUpdate, repository: Repository) -> CropResponse:
    return service.update_crop(repository, crop_id, body)


@router.delete(
    "/{crop_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_crop(crop_id: int, repository: Repository) -> None:
    """Soft delete: the row stays, but it is no longer returned."""
    service.delete_crop(repository, crop_id)
