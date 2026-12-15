from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.schemas.sensors import SensorCreate, SensorListParams, SensorUpdate
from api.services import clock
from api.services.pagination import build_page


class SensorStore(Protocol):
    def list_sensors(
        self, limit: int, offset: int, farm_id: int | None, sensor_type_id: int | None
    ) -> tuple[Sequence[Any], int]: ...
    def get_sensor(self, sensor_id: int) -> Any | None: ...
    def serial_number_taken(
        self, serial_number: str, exclude_id: int | None = None
    ) -> bool: ...
    def farm_exists(self, farm_id: int) -> bool: ...
    def sensor_type_exists(self, type_id: int) -> bool: ...
    def create_sensor(self, values: dict[str, Any]) -> int: ...
    def update_sensor(self, sensor_id: int, changes: dict[str, Any]) -> None: ...


def _check_serial_number_is_free(
    store: SensorStore, serial_number: str, exclude_id: int | None = None
):
    if store.serial_number_taken(serial_number, exclude_id):
        raise ConflictError(
            f"A sensor with serial number '{serial_number}' already exists. "
            "Serial numbers stay reserved after a sensor is deleted."
        )


def _check_references(store: SensorStore, values: dict[str, Any]):
    checks = {
        "farm_id": (store.farm_exists, "Farm"),
        "sensor_type_id": (store.sensor_type_exists, "Sensor type"),
    }
    for field, (exists, label) in checks.items():
        if field in values and not exists(values[field]):
            raise InvalidReferenceError(f"{label} {values[field]} does not exist")


def list_sensors(store: SensorStore, params: SensorListParams):
    items, total = store.list_sensors(
        params.limit, params.offset, params.farm_id, params.sensor_type_id
    )
    return build_page(items, total, params)


def get_sensor(store: SensorStore, sensor_id: int):
    sensor = store.get_sensor(sensor_id)
    if sensor is None:
        raise NotFoundError(f"Sensor {sensor_id} not found")
    return sensor


def create_sensor(store: SensorStore, data: SensorCreate):
    values = data.model_dump()
    _check_serial_number_is_free(store, data.serial_number)
    _check_references(store, values)
    now = clock.now()
    sensor_id = store.create_sensor({**values, "created_at": now, "updated_at": now})
    return get_sensor(store, sensor_id)


def update_sensor(store: SensorStore, sensor_id: int, data: SensorUpdate):
    get_sensor(store, sensor_id)
    changes = data.model_dump(exclude_unset=True)
    if "serial_number" in changes:
        _check_serial_number_is_free(
            store, changes["serial_number"], exclude_id=sensor_id
        )
    _check_references(store, changes)
    store.update_sensor(sensor_id, {**changes, "updated_at": clock.now()})
    return get_sensor(store, sensor_id)


def delete_sensor(store: SensorStore, sensor_id: int):
    get_sensor(store, sensor_id)
    store.update_sensor(sensor_id, {"is_deleted": True, "updated_at": clock.now()})
