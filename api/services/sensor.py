from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import NotFoundError, UnknownReferenceError
from api.schemas.pagination import Page, PageParams
from api.schemas.sensor import (
    FarmSummary,
    SensorCreate,
    SensorResponse,
    SensorUpdate,
)


class SensorData(Protocol):
    def list_sensors(
        self,
        limit: int,
        offset: int,
        farm_id: int | None,
        sensor_type_id: int | None,
    ) -> tuple[Sequence[Any], int]: ...
    def get_sensor(self, sensor_id: int) -> Any | None: ...
    def farm_exists(self, farm_id: int) -> bool: ...
    def find_sensor_type_id(self, name: str) -> int | None: ...
    def add_sensor(
        self, farm_id: int, sensor_type_id: int, serial_number: str
    ) -> Any: ...
    def update_sensor(self, sensor: Any, changes: dict[str, Any]) -> Any: ...
    def delete_sensor(self, sensor: Any) -> None: ...


def to_response(sensor: Any) -> SensorResponse:
    return SensorResponse(
        id=sensor.id,
        serial_number=sensor.serial_number,
        sensor_type=sensor.sensor_type.name,
        farm=FarmSummary.model_validate(sensor.farm),
        created_at=sensor.created_at,
        updated_at=sensor.updated_at,
    )


def _check_farm(data: SensorData, farm_id: int) -> None:
    if not data.farm_exists(farm_id):
        raise UnknownReferenceError(f"Farm {farm_id} does not exist.")


def _sensor_type_id(data: SensorData, name: str) -> int:
    type_id = data.find_sensor_type_id(name)
    if type_id is None:
        raise UnknownReferenceError(f"Sensor type '{name}' does not exist.")
    return type_id


def _existing_sensor(data: SensorData, sensor_id: int) -> Any:
    sensor = data.get_sensor(sensor_id)
    if sensor is None:
        raise NotFoundError(f"Sensor {sensor_id} does not exist.")
    return sensor


def list_sensors(
    data: SensorData,
    params: PageParams,
    farm_id: int | None,
    sensor_type: str | None,
) -> Page[SensorResponse]:
    if farm_id is not None:
        _check_farm(data, farm_id)
    type_id = None if sensor_type is None else _sensor_type_id(data, sensor_type)
    rows, total = data.list_sensors(params.limit, params.offset, farm_id, type_id)
    return Page(
        items=[to_response(sensor) for sensor in rows],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def get_sensor(data: SensorData, sensor_id: int) -> SensorResponse:
    return to_response(_existing_sensor(data, sensor_id))


def create_sensor(data: SensorData, body: SensorCreate) -> SensorResponse:
    _check_farm(data, body.farm_id)
    type_id = _sensor_type_id(data, body.sensor_type)
    sensor = data.add_sensor(body.farm_id, type_id, body.serial_number)
    return to_response(sensor)


def update_sensor(
    data: SensorData, sensor_id: int, body: SensorUpdate
) -> SensorResponse:
    sensor = _existing_sensor(data, sensor_id)
    changes = body.model_dump(exclude_unset=True)
    if "sensor_type" in changes:
        changes["sensor_type_id"] = _sensor_type_id(data, changes.pop("sensor_type"))
    return to_response(data.update_sensor(sensor, changes))


def delete_sensor(data: SensorData, sensor_id: int) -> None:
    data.delete_sensor(_existing_sensor(data, sensor_id))
