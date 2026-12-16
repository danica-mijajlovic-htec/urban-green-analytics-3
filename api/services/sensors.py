import time
from typing import Protocol

from api.data_access.models.sensor import Sensor
from api.errors import ApplicationError, ErrorCode
from api.schemas.common import PaginatedResponse
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorPatch,
    SensorResponse,
)


class SensorStore(Protocol):
    """Define the data access contract for sensors."""

    def list_sensors(
        self,
        *,
        limit: int,
        offset: int,
        farm_id: int | None = None,
        sensor_type_id: int | None = None,
        serial_number: str | None = None,
    ) -> tuple[list[Sensor], int]: ...

    def get_sensor(self, sensor_id: int, for_update: bool = False) -> Sensor | None: ...

    def farm_exists(self, farm_id: int) -> bool: ...

    def sensor_type_exists(self, sensor_type_id: int) -> bool: ...

    def create_sensor(self, data: dict[str, object], now: int) -> Sensor: ...

    def update_sensor(
        self, sensor_id: int, changes: dict[str, object], now: int
    ) -> Sensor: ...

    def delete_sensor(self, sensor_id: int, now: int) -> None: ...

    def commit(self) -> None: ...


def _require_sensor(
    store: SensorStore,
    sensor_id: int,
    for_update: bool = False,
) -> Sensor:
    sensor = store.get_sensor(sensor_id, for_update=for_update)

    if sensor is None:
        raise ApplicationError(
            ErrorCode.RESOURCE_NOT_FOUND,
            "Sensor was not found.",
        )

    return sensor


def _validate_sensor_type(
    store: SensorStore,
    sensor_type_id: int | None,
) -> None:
    if sensor_type_id is not None and not store.sensor_type_exists(sensor_type_id):
        raise ApplicationError(
            ErrorCode.INVALID_REFERENCE,
            "sensor_type_id does not reference an active sensor type.",
        )


def list_sensors(
    store: SensorStore,
    filters: SensorFilters,
) -> PaginatedResponse[SensorResponse]:
    rows, total = store.list_sensors(
        limit=filters.limit,
        offset=filters.offset,
        farm_id=filters.farm_id,
        sensor_type_id=filters.sensor_type_id,
        serial_number=filters.serial_number,
    )

    items = [SensorResponse.model_validate(row) for row in rows]

    return PaginatedResponse[SensorResponse](
        items=items,
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_sensor(
    store: SensorStore,
    sensor_id: int,
) -> SensorResponse:
    sensor = _require_sensor(store, sensor_id)
    return SensorResponse.model_validate(sensor)


def create_sensor(
    store: SensorStore,
    data: SensorCreate,
) -> SensorResponse:
    if not store.farm_exists(data.farm_id):
        raise ApplicationError(
            ErrorCode.INVALID_REFERENCE,
            "farm_id does not reference an active farm.",
        )

    _validate_sensor_type(store, data.sensor_type_id)

    sensor = store.create_sensor(data.model_dump(), int(time.time()))
    response = SensorResponse.model_validate(sensor)
    store.commit()

    return response


def update_sensor(
    store: SensorStore,
    sensor_id: int,
    data: SensorPatch,
) -> SensorResponse:
    _require_sensor(store, sensor_id, for_update=True)
    _validate_sensor_type(store, data.sensor_type_id)

    sensor = store.update_sensor(
        sensor_id,
        data.model_dump(exclude_unset=True),
        int(time.time()),
    )
    response = SensorResponse.model_validate(sensor)
    store.commit()

    return response


def delete_sensor(store: SensorStore, sensor_id: int) -> None:
    _require_sensor(store, sensor_id, for_update=True)

    store.delete_sensor(sensor_id, int(time.time()))
    store.commit()
