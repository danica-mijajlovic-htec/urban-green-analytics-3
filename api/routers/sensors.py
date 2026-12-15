from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.sensors import SensorRepository, get_sensor_repository
from api.pagination import PageParams, page_params
from api.schemas.common import ErrorResponse, Page
from api.schemas.sensors import SensorCreate, SensorFilters, SensorOut, SensorUpdate
from api.services import sensors as sensor_service

router = APIRouter(prefix="/sensors", tags=["Sensors"])

Store = Annotated[SensorRepository, Depends(get_sensor_repository)]

_NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Sensor not found or deleted."}
}
_INVALID = {
    422: {
        "model": ErrorResponse,
        "description": "Invalid input, or a farm or sensor type that does not exist.",
    }
}
_CONFLICT = {
    409: {"model": ErrorResponse, "description": "The serial number is taken."}
}


@router.get("", response_model=Page[SensorOut], summary="List sensors")
def list_sensors(
    store: Store,
    page: Annotated[PageParams, Depends(page_params)],
    farm_id: Annotated[int | None, Query(gt=0)] = None,
    sensor_type_id: Annotated[int | None, Query(gt=0)] = None,
    serial_number: Annotated[
        str | None,
        Query(description="Part of the serial number, case-insensitive."),
    ] = None,
):
    filters = SensorFilters(
        farm_id=farm_id,
        sensor_type_id=sensor_type_id,
        serial_number=serial_number,
    )
    return sensor_service.list_sensors(store, filters, page)


@router.post(
    "",
    response_model=SensorOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a sensor on a farm",
    responses={**_INVALID, **_CONFLICT},
)
def create_sensor(store: Store, data: SensorCreate):
    return sensor_service.create_sensor(store, data)


@router.get(
    "/{sensor_id}",
    response_model=SensorOut,
    summary="Get a sensor",
    responses=_NOT_FOUND,
)
def get_sensor(store: Store, sensor_id: int):
    return sensor_service.get_sensor(store, sensor_id)


@router.patch(
    "/{sensor_id}",
    response_model=SensorOut,
    summary="Update a sensor",
    description=(
        "Send only the fields that should change. "
        "The farm of a sensor cannot be changed."
    ),
    responses={**_NOT_FOUND, **_INVALID, **_CONFLICT},
)
def update_sensor(store: Store, sensor_id: int, data: SensorUpdate):
    return sensor_service.update_sensor(store, sensor_id, data)


@router.delete(
    "/{sensor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a sensor",
    responses=_NOT_FOUND,
)
def delete_sensor(store: Store, sensor_id: int) -> None:
    sensor_service.delete_sensor(store, sensor_id)
