from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.pagination import Page
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorRead,
    SensorUpdate,
)
from api.services.access import Action, CurrentUser, Resource
from api.services.clock import now_epoch


class SensorStore(Protocol):
    def list_sensors(
        self,
        *,
        limit: int,
        offset: int,
        farm_id: int | None,
        sensor_type_id: int | None,
        farm_ids: frozenset[int] | None,
    ) -> tuple[list[Any], int]: ...

    def get_sensor(
        self, sensor_id: int, *, farm_ids: frozenset[int] | None
    ) -> Any | None: ...

    def find_sensor_by_serial(self, serial_number: str) -> Any | None: ...

    def farm_exists(self, farm_id: int) -> bool: ...

    def sensor_type_exists(self, sensor_type_id: int) -> bool: ...

    def add_sensor(self, values: dict[str, Any]) -> Any: ...

    def update_sensor(self, sensor_id: int, values: dict[str, Any]) -> Any | None: ...

    def soft_delete_sensor(self, sensor_id: int, now: int) -> None: ...


class SensorService:
    def __init__(
        self,
        store: SensorStore,
        *,
        user: CurrentUser,
        clock: Callable[[], int] = now_epoch,
    ) -> None:
        self.store = store
        self.user = user
        self.clock = clock

    def _farms(self, action: Action) -> frozenset[int] | None:
        """The farms whose sensors the user may do the action on; None
        means every farm."""
        return self.user.farms_for(Resource.SENSORS, action)

    def list_sensors(self, filters: SensorFilters) -> Page[SensorRead]:
        sensors, total = self.store.list_sensors(
            limit=filters.limit,
            offset=filters.offset,
            farm_id=filters.farm_id,
            sensor_type_id=filters.sensor_type_id,
            farm_ids=self._farms(Action.READ),
        )
        return Page[SensorRead](
            items=[SensorRead.model_validate(sensor) for sensor in sensors],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_sensor(self, sensor_id: int) -> SensorRead:
        # A sensor on a farm outside the user's farms gets the same 404
        # as a sensor that doesn't exist.
        sensor = self.store.get_sensor(sensor_id, farm_ids=self._farms(Action.READ))
        if sensor is None:
            raise _not_found(sensor_id)
        return SensorRead.model_validate(sensor)

    def create_sensor(self, data: SensorCreate) -> SensorRead:
        problems = []
        if not self._may_write_on(data.farm_id) or not self.store.farm_exists(
            data.farm_id
        ):
            problems.append({"field": "body.farm_id", "message": "Unknown farm."})
        if not self.store.sensor_type_exists(data.sensor_type_id):
            problems.append(
                {"field": "body.sensor_type_id", "message": "Unknown sensor type."}
            )
        if problems:
            raise UnprocessableError(
                "Some referenced resources do not exist.", problems
            )
        self._ensure_serial_is_free(data.serial_number)
        now = self.clock()
        sensor = self.store.add_sensor(
            {**data.model_dump(), "created_at": now, "updated_at": now}
        )
        return SensorRead.model_validate(sensor)

    def update_sensor(self, sensor_id: int, data: SensorUpdate) -> SensorRead:
        if self.store.get_sensor(sensor_id, farm_ids=self._farms(Action.WRITE)) is None:
            raise _not_found(sensor_id)
        values = data.model_dump(exclude_unset=True)
        type_id = values.get("sensor_type_id")
        if type_id is not None and not self.store.sensor_type_exists(type_id):
            raise UnprocessableError(
                f"Sensor type {type_id} does not exist.",
                [{"field": "body.sensor_type_id", "message": "Unknown id."}],
            )
        if "serial_number" in values:
            self._ensure_serial_is_free(values["serial_number"], own_id=sensor_id)
        values["updated_at"] = self.clock()
        sensor = self.store.update_sensor(sensor_id, values)
        if sensor is None:
            raise _not_found(sensor_id)
        return SensorRead.model_validate(sensor)

    def delete_sensor(self, sensor_id: int) -> None:
        if self.store.get_sensor(sensor_id, farm_ids=self._farms(Action.WRITE)) is None:
            raise _not_found(sensor_id)
        self.store.soft_delete_sensor(sensor_id, self.clock())

    def _may_write_on(self, farm_id: int) -> bool:
        farms = self._farms(Action.WRITE)
        return farms is None or farm_id in farms

    def _ensure_serial_is_free(
        self, serial_number: str, own_id: int | None = None
    ) -> None:
        existing = self.store.find_sensor_by_serial(serial_number)
        if existing is None or existing.id == own_id:
            return
        holder = "a deleted sensor" if existing.is_deleted else "another sensor"
        raise ConflictError(
            f"The serial number '{serial_number}' is already used by {holder}.",
            [{"field": "body.serial_number", "message": "Already in use."}],
        )


def _not_found(sensor_id: int) -> NotFoundError:
    return NotFoundError(f"Sensor {sensor_id} does not exist.")
