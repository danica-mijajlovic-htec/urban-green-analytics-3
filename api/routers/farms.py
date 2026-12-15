from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from api.data_access.farms import FarmRepository
from api.db import get_session
from api.schemas.common import PaginatedResponse
from api.schemas.errors import ErrorResponse
from api.schemas.farms import (
    FarmCreate,
    FarmFilters,
    FarmPatch,
    FarmResponse,
)
from api.services import farms
from api.services.farms import FarmStore

router = APIRouter(
    prefix="/farms",
    tags=["Farms"],
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def get_farm_store(
    session: Annotated[Session, Depends(get_session)],
) -> FarmStore:
    """Provide a farm repository."""
    return FarmRepository(session)


Store = Annotated[FarmStore, Depends(get_farm_store)]
Filters = Annotated[FarmFilters, Query()]
FarmId = Annotated[int, Path(gt=0, le=9223372036854775807)]


@router.get("", summary="List farms")
def list_farms(
    filters: Filters,
    store: Store,
) -> PaginatedResponse[FarmResponse]:
    """List active farms with pagination and optional filters."""
    return farms.list_farms(store, filters)


@router.get(
    "/{farm_id}",
    name="get_farm",
    responses={404: {"model": ErrorResponse}},
)
def get_farm(farm_id: FarmId, store: Store) -> FarmResponse:
    """Return an active farm by its identifier."""
    return farms.get_farm(store, farm_id)


@router.post(
    "",
    status_code=201,
    responses={409: {"model": ErrorResponse}},
)
def create_farm(
    data: FarmCreate,
    request: Request,
    response: Response,
    store: Store,
) -> FarmResponse:
    """Create a farm using active reference values."""
    farm = farms.create_farm(store, data)

    response.headers["Location"] = str(request.url_for("get_farm", farm_id=farm.id))

    return farm


@router.patch(
    "/{farm_id}",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_farm(
    farm_id: FarmId,
    data: FarmPatch,
    store: Store,
) -> FarmResponse:
    """Update selected fields of an active farm."""
    return farms.update_farm(store, farm_id, data)


@router.delete(
    "/{farm_id}",
    status_code=204,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def delete_farm(farm_id: FarmId, store: Store) -> Response:
    """Soft-delete a farm without active sensors or permissions."""
    farms.delete_farm(store, farm_id)

    return Response(status_code=204)
