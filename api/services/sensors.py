import time
from typing import Protocol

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
        self, filters: SensorFilters
    ) -> tuple[list[SensorResponse], int]: ...

    def get_sensor(
        self, sensor_id: int, for_update: bool = False
    ) -> SensorResponse | None: ...

    def farm_exists(self, farm_id: int) -> bool: ...

    def sensor_type_exists(self, sensor_type_id: int) -> bool: ...

    def create_sensor(self, data: SensorCreate, now: int) -> SensorResponse: ...

    def update_sensor(
        self, sensor_id: int, data: SensorPatch, now: int
    ) -> SensorResponse: ...

    def delete_sensor(self, sensor_id: int, now: int) -> None: ...


def _require_sensor(
    store: SensorStore,
    sensor_id: int,
    for_update: bool = False,
) -> SensorResponse:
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
    items, total = store.list_sensors(filters)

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
    return _require_sensor(store, sensor_id)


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

    return store.create_sensor(data, int(time.time()))


def update_sensor(
    store: SensorStore,
    sensor_id: int,
    data: SensorPatch,
) -> SensorResponse:
    _require_sensor(store, sensor_id, for_update=True)
    _validate_sensor_type(store, data.sensor_type_id)

    return store.update_sensor(sensor_id, data, int(time.time()))


def delete_sensor(store: SensorStore, sensor_id: int) -> None:
    _require_sensor(store, sensor_id, for_update=True)

    store.delete_sensor(sensor_id, int(time.time()))
