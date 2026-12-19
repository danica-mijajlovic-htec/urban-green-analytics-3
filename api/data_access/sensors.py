from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.authorization_types import FarmScope
from api.data_access.scope import farm_scope_condition
from api.db import get_session
from api.models import Farm, Sensor, SensorType


class SensorRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_sensors(
        self,
        *,
        farm_scope: FarmScope,
        limit: int,
        offset: int,
        farm_id: int | None,
        sensor_type_id: int | None,
    ) -> tuple[list[Sensor], int]:
        conditions = [farm_scope_condition(Sensor.farm_id, farm_scope)]
        if farm_id is not None:
            conditions.append(Sensor.farm_id == farm_id)
        if sensor_type_id is not None:
            conditions.append(Sensor.sensor_type_id == sensor_type_id)
        total = self.session.scalar(select(func.count(Sensor.id)).where(*conditions))
        sensors = self.session.scalars(
            self._select_sensors()
            .where(*conditions)
            .order_by(Sensor.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(sensors), total or 0

    def get_sensor(self, sensor_id: int, *, farm_scope: FarmScope) -> Sensor | None:
        return self.session.scalar(
            self._select_sensors().where(
                Sensor.id == sensor_id,
                farm_scope_condition(Sensor.farm_id, farm_scope),
            )
        )

    def find_sensor_by_serial(self, serial_number: str) -> Sensor | None:
        return self.session.scalar(
            select(Sensor)
            .where(Sensor.serial_number == serial_number)
            .execution_options(include_deleted=True)
        )

    def farm_exists(self, farm_id: int) -> bool:
        return (
            self.session.scalar(select(Farm.id).where(Farm.id == farm_id)) is not None
        )

    def sensor_type_exists(self, sensor_type_id: int) -> bool:
        found = self.session.scalar(
            select(SensorType.id).where(SensorType.id == sensor_type_id)
        )
        return found is not None

    def add_sensor(self, values: dict[str, Any]) -> Sensor | None:
        sensor = Sensor(**values)
        self.session.add(sensor)
        self.session.commit()
        return self.get_sensor(sensor.id, farm_scope=None)

    def update_sensor(
        self, sensor_id: int, values: dict[str, Any], *, farm_scope: FarmScope
    ) -> Sensor | None:
        sensor = self.get_sensor(sensor_id, farm_scope=farm_scope)
        if sensor is None:
            return None
        for field, value in values.items():
            setattr(sensor, field, value)
        self.session.commit()
        return self.get_sensor(sensor_id, farm_scope=farm_scope)

    def soft_delete_sensor(
        self, sensor_id: int, now: int, *, farm_scope: FarmScope
    ) -> None:
        sensor = self.get_sensor(sensor_id, farm_scope=farm_scope)
        if sensor is None:
            return
        sensor.is_deleted = True
        sensor.updated_at = now
        self.session.commit()

    def _select_sensors(self):
        return select(Sensor).options(joinedload(Sensor.sensor_type))


def get_sensor_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SensorRepository:
    return SensorRepository(session)
