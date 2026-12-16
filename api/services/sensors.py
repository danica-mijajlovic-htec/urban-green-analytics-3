from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.pagination import PageParams
from api.schemas.common import ErrorDetail, Page
from api.schemas.sensors import SensorCreate, SensorFilters, SensorOut, SensorUpdate


class SensorStore(Protocol):
    def list(
        self, filters: SensorFilters, page: PageParams
    ) -> tuple[list[Any], int]: ...
    def get(self, sensor_id: int) -> Any | None: ...
    def serial_taken(self, serial: str, exclude_id: int | None = None) -> bool: ...
    def reference_exists(self, kind: str, ref_id: int) -> bool: ...
    def create(self, values: dict[str, Any]) -> int: ...
    def update(self, sensor_id: int, changes: dict[str, Any]) -> None: ...
    def mark_deleted(self, sensor_id: int) -> None: ...
    def commit(self) -> None: ...


# (key in our data, field the client sees, reference kind, label)
_REFERENCES = (
    ("farm_id", "farm_id", "farm", "Farm"),
    ("sensor_type_id", "sensor_type_id", "sensor_type", "Sensor type"),
)


def _get_or_404(store: SensorStore, sensor_id: int) -> Any:
    sensor = store.get(sensor_id)
    if sensor is None:
        raise NotFoundError(f"Sensor {sensor_id} not found.")
    return sensor


def _check_serial(
    store: SensorStore, serial: str, exclude_id: int | None = None
) -> None:
    if store.serial_taken(serial, exclude_id=exclude_id):
        raise ConflictError(
            f"A sensor with serial number '{serial}' already exists.",
            details=[ErrorDetail(field="serial_number", message="Already taken.")],
        )


def _check_references(store: SensorStore, values: dict[str, Any]) -> None:
    for key, field, kind, label in _REFERENCES:
        ref_id = values.get(key)
        if ref_id is not None and not store.reference_exists(kind, ref_id):
            raise InvalidReferenceError(
                f"{label} {ref_id} does not exist.",
                details=[ErrorDetail(field=field, message="Does not exist.")],
            )


def list_sensors(
    store: SensorStore, filters: SensorFilters, page: PageParams
) -> Page[SensorOut]:
    sensors, total = store.list(filters, page)
    return Page[SensorOut](
        items=[SensorOut.from_model(sensor) for sensor in sensors],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


def get_sensor(store: SensorStore, sensor_id: int) -> SensorOut:
    return SensorOut.from_model(_get_or_404(store, sensor_id))


def create_sensor(store: SensorStore, data: SensorCreate) -> SensorOut:
    values = data.model_dump()
    _check_serial(store, values["serial_number"])
    _check_references(store, values)
    sensor_id = store.create(values)
    store.commit()
    return get_sensor(store, sensor_id)


def update_sensor(store: SensorStore, sensor_id: int, data: SensorUpdate) -> SensorOut:
    _get_or_404(store, sensor_id)
    changes = data.model_dump(exclude_unset=True)
    if "serial_number" in changes:
        _check_serial(store, changes["serial_number"], exclude_id=sensor_id)
    _check_references(store, changes)
    store.update(sensor_id, changes)
    store.commit()
    return get_sensor(store, sensor_id)


def delete_sensor(store: SensorStore, sensor_id: int) -> None:
    """Soft-delete the sensor."""
    _get_or_404(store, sensor_id)
    store.mark_deleted(sensor_id)
    store.commit()
