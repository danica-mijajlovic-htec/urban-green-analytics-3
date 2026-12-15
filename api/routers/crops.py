from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from api.data_access.crops import CropRepository
from api.db import get_session
from api.schemas.common import PaginatedResponse
from api.schemas.crops import (
    CropCreate,
    CropFilters,
    CropPatch,
    CropResponse,
)
from api.schemas.errors import ErrorResponse
from api.services import crops
from api.services.crops import CropStore

router = APIRouter(
    prefix="/crops",
    tags=["Crops"],
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def get_crop_store(
    session: Annotated[Session, Depends(get_session)],
) -> CropStore:
    """Provide a crop repository."""
    return CropRepository(session)


Store = Annotated[CropStore, Depends(get_crop_store)]
Filters = Annotated[CropFilters, Query()]
CropId = Annotated[int, Path(gt=0, le=9223372036854775807)]


@router.get("", summary="List crops")
def list_crops(
    filters: Filters,
    store: Store,
) -> PaginatedResponse[CropResponse]:
    """List active crops with pagination and filters."""
    return crops.list_crops(store, filters)


@router.get(
    "/{crop_id}",
    name="get_crop",
    responses={404: {"model": ErrorResponse}},
)
def get_crop(crop_id: CropId, store: Store) -> CropResponse:
    """Return an active crop by its identifier."""
    return crops.get_crop(store, crop_id)


@router.post(
    "",
    status_code=201,
    responses={409: {"model": ErrorResponse}},
)
def create_crop(
    data: CropCreate,
    request: Request,
    response: Response,
    store: Store,
) -> CropResponse:
    """Create a crop using an active category."""
    crop = crops.create_crop(store, data)

    response.headers["Location"] = str(request.url_for("get_crop", crop_id=crop.id))

    return crop


@router.patch(
    "/{crop_id}",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_crop(
    crop_id: CropId,
    data: CropPatch,
    store: Store,
) -> CropResponse:
    """Update selected fields of an active crop."""
    return crops.update_crop(store, crop_id, data)


@router.delete(
    "/{crop_id}",
    status_code=204,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def delete_crop(crop_id: CropId, store: Store) -> Response:
    """Soft-delete a crop without active harvests."""
    crops.delete_crop(store, crop_id)

    return Response(status_code=204)
