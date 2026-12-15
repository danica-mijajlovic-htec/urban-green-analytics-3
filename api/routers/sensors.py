from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from api.data_access.sensors import SensorRepository
from api.db import get_session
from api.schemas.common import PaginatedResponse
from api.schemas.errors import ErrorResponse
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorPatch,
    SensorResponse,
)
from api.services import sensors
from api.services.sensors import SensorStore

router = APIRouter(
    prefix="/sensors",
    tags=["Sensors"],
    responses={
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def get_sensor_store(
    session: Annotated[Session, Depends(get_session)],
) -> SensorStore:
    """Provide a sensor repository."""
    return SensorRepository(session)


Store = Annotated[SensorStore, Depends(get_sensor_store)]
Filters = Annotated[SensorFilters, Query()]
SensorId = Annotated[int, Path(gt=0, le=9223372036854775807)]


@router.get("", summary="List sensors")
def list_sensors(
    filters: Filters,
    store: Store,
) -> PaginatedResponse[SensorResponse]:
    """List active sensors with pagination and filters."""
    return sensors.list_sensors(store, filters)


@router.get(
    "/{sensor_id}",
    name="get_sensor",
    responses={404: {"model": ErrorResponse}},
)
def get_sensor(sensor_id: SensorId, store: Store) -> SensorResponse:
    """Return an active sensor by its identifier."""
    return sensors.get_sensor(store, sensor_id)


@router.post(
    "",
    status_code=201,
    responses={409: {"model": ErrorResponse}},
)
def create_sensor(
    data: SensorCreate,
    request: Request,
    response: Response,
    store: Store,
) -> SensorResponse:
    """Install a sensor in an active farm."""
    sensor = sensors.create_sensor(store, data)

    response.headers["Location"] = str(
        request.url_for("get_sensor", sensor_id=sensor.id)
    )

    return sensor


@router.patch(
    "/{sensor_id}",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_sensor(
    sensor_id: SensorId,
    data: SensorPatch,
    store: Store,
) -> SensorResponse:
    """Update a sensor without changing its farm."""
    return sensors.update_sensor(store, sensor_id, data)


@router.delete(
    "/{sensor_id}",
    status_code=204,
    responses={404: {"model": ErrorResponse}},
)
def delete_sensor(sensor_id: SensorId, store: Store) -> Response:
    """Mark an active sensor as deleted."""
    sensors.delete_sensor(store, sensor_id)

    return Response(status_code=204)
