from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.sensors import SensorRepository, get_sensor_repository
from api.schemas.common import ErrorResponse, Page, PathId
from api.schemas.sensors import (
    SensorCreate,
    SensorListParams,
    SensorResponse,
    SensorUpdate,
)
from api.services import sensors

router = APIRouter(prefix="/sensors", tags=["Sensors"])

Store = Annotated[SensorRepository, Depends(get_sensor_repository)]
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Sensor not found"}}
CONFLICT = {
    409: {"model": ErrorResponse, "description": "Serial number already exists"}
}


@router.get("", response_model=Page[SensorResponse])
def list_sensors(params: Annotated[SensorListParams, Query()], store: Store):
    # List sensors, optionally only those of one farm or one sensor type
    return sensors.list_sensors(store, params)


@router.post(
    "",
    response_model=SensorResponse,
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT,
)
def create_sensor(
    data: SensorCreate, request: Request, response: Response, store: Store
):
    # Install sensor in a farm, serial numbers stay unique after delete.
    sensor = sensors.create_sensor(store, data)
    response.headers["Location"] = str(
        request.url_for("get_sensor", sensor_id=str(sensor.id))
    )
    return sensor


@router.get("/{sensor_id}", response_model=SensorResponse, responses=NOT_FOUND)
def get_sensor(sensor_id: PathId, store: Store):
    # Get one sensor (deleted sensors return 404).
    return sensors.get_sensor(store, sensor_id)


@router.patch(
    "/{sensor_id}", response_model=SensorResponse, responses={**NOT_FOUND, **CONFLICT}
)
def update_sensor(sensor_id: PathId, data: SensorUpdate, store: Store):
    # Change the serial number or the type (can't change the farm).
    return sensors.update_sensor(store, sensor_id, data)


@router.delete(
    "/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_sensor(sensor_id: PathId, store: Store):
    # Mark a sensor as deleted.
    sensors.delete_sensor(store, sensor_id)
