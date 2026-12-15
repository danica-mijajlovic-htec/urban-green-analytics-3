from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.crops import CropRepository, get_crop_repository
from api.schemas.common import ErrorResponse, Page, PathId
from api.schemas.crops import CropCreate, CropListParams, CropResponse, CropUpdate
from api.services import crops

router = APIRouter(prefix="/crops", tags=["Crops"])

Store = Annotated[CropRepository, Depends(get_crop_repository)]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Crop not found"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Crop name already exists"}}


@router.get("", response_model=Page[CropResponse])
def list_crops(params: Annotated[CropListParams, Query()], store: Store):
    # List crops, optionally only those of one category.
    return crops.list_crops(store, params)


@router.post(
    "",
    response_model=CropResponse,
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT,
)
def create_crop(data: CropCreate, request: Request, response: Response, store: Store):
    # Create a crop, names stay unique even after a crop is deleted.
    crop = crops.create_crop(store, data)
    response.headers["Location"] = str(
        request.url_for("get_crop", crop_id=str(crop.id))
    )
    return crop


@router.get("/{crop_id}", response_model=CropResponse, responses=NOT_FOUND)
def get_crop(crop_id: PathId, store: Store):
    # Get one crop, deleted crops return 404.
    return crops.get_crop(store, crop_id)


@router.patch(
    "/{crop_id}", response_model=CropResponse, responses={**NOT_FOUND, **CONFLICT}
)
def update_crop(crop_id: PathId, data: CropUpdate, store: Store):
    # Change the fields that are sent and keep the others.
    return crops.update_crop(store, crop_id, data)


@router.delete(
    "/{crop_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_crop(crop_id: PathId, store: Store):
    # Mark a crop as deleted, its harvests are kept.
    crops.delete_crop(store, crop_id)
