from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.crops import CropRepository, get_crop_repository
from api.pagination import PageParams, page_params
from api.schemas.common import ErrorResponse, Page
from api.schemas.crops import CropCreate, CropFilters, CropOut, CropUpdate
from api.services import crops as crop_service

router = APIRouter(prefix="/crops", tags=["Crops"])

Store = Annotated[CropRepository, Depends(get_crop_repository)]

_NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Crop not found or deleted."}
}
_INVALID = {
    422: {
        "model": ErrorResponse,
        "description": "Invalid input, or a crop category that does not exist.",
    }
}
_CONFLICT = {409: {"model": ErrorResponse, "description": "The crop name is taken."}}


@router.get("", response_model=Page[CropOut], summary="List crops")
def list_crops(
    store: Store,
    page: Annotated[PageParams, Depends(page_params)],
    name: Annotated[
        str | None, Query(description="Part of the name, case-insensitive.")
    ] = None,
    crop_category_id: Annotated[int | None, Query(gt=0)] = None,
):
    filters = CropFilters(name=name, crop_category_id=crop_category_id)
    return crop_service.list_crops(store, filters, page)


@router.post(
    "",
    response_model=CropOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a crop",
    responses={**_INVALID, **_CONFLICT},
)
def create_crop(store: Store, data: CropCreate):
    return crop_service.create_crop(store, data)


@router.get(
    "/{crop_id}",
    response_model=CropOut,
    summary="Get a crop",
    responses=_NOT_FOUND,
)
def get_crop(store: Store, crop_id: int):
    return crop_service.get_crop(store, crop_id)


@router.patch(
    "/{crop_id}",
    response_model=CropOut,
    summary="Update a crop",
    description="Send only the fields that should change.",
    responses={**_NOT_FOUND, **_INVALID, **_CONFLICT},
)
def update_crop(store: Store, crop_id: int, data: CropUpdate):
    return crop_service.update_crop(store, crop_id, data)


@router.delete(
    "/{crop_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a crop",
    description=(
        "Marks the crop as deleted. "
        "Harvests of the crop are kept as historical records."
    ),
    responses=_NOT_FOUND,
)
def delete_crop(store: Store, crop_id: int) -> None:
    crop_service.delete_crop(store, crop_id)
