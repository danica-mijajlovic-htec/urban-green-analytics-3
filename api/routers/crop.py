from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.crop import CropRepository, get_crop_repository
from api.schemas.crop import CropCreate, CropResponse, CropUpdate
from api.schemas.pagination import Page, PageParams
from api.services import crop as service

router = APIRouter(prefix="/crops", tags=["crops"])

Repository = Annotated[CropRepository, Depends(get_crop_repository)]
Pagination = Annotated[PageParams, Query()]
CategoryFilter = Annotated[
    str | None, Query(description="Only crops in this category.")
]


@router.get("")
def list_crops(
    repository: Repository, page: Pagination, category: CategoryFilter = None
) -> Page[CropResponse]:
    return service.list_crops(repository, page, category)


@router.get("/{crop_id}")
def get_crop(crop_id: int, repository: Repository) -> CropResponse:
    return service.get_crop(repository, crop_id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_crop(body: CropCreate, repository: Repository) -> CropResponse:
    return service.create_crop(repository, body)


@router.patch("/{crop_id}")
def update_crop(crop_id: int, body: CropUpdate, repository: Repository) -> CropResponse:
    return service.update_crop(repository, crop_id, body)


@router.delete("/{crop_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_crop(crop_id: int, repository: Repository) -> None:
    service.delete_crop(repository, crop_id)
