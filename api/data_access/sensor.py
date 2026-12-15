from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.data_access.integrity import raise_conflict
from api.data_access.models import Farm, Sensor, SensorType
from api.db import get_session

SENSOR_RELATIONS = (joinedload(Sensor.farm), joinedload(Sensor.sensor_type))

UNIQUE_RULES = {
    "sensors_serial_number_key": "A sensor with this serial number already exists."
}


class SensorRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_sensors(
        self,
        limit: int,
        offset: int,
        farm_id: int | None,
        sensor_type_id: int | None,
    ) -> tuple[Sequence[Sensor], int]:
        conditions = []
        if farm_id is not None:
            conditions.append(Sensor.farm_id == farm_id)
        if sensor_type_id is not None:
            conditions.append(Sensor.sensor_type_id == sensor_type_id)

        rows = self.session.scalars(
            select(Sensor)
            .where(*conditions)
            .options(*SENSOR_RELATIONS)
            .order_by(Sensor.id)
            .limit(limit)
            .offset(offset)
        ).all()
        total = self.session.scalar(
            select(func.count()).select_from(Sensor).where(*conditions)
        )
        return rows, total or 0

    def get_sensor(self, sensor_id: int) -> Sensor | None:
        return self.session.get(Sensor, sensor_id, options=SENSOR_RELATIONS)

    def farm_exists(self, farm_id: int) -> bool:
        return self.session.get(Farm, farm_id) is not None

    def find_sensor_type_id(self, name: str) -> int | None:
        return self.session.scalar(select(SensorType.id).where(SensorType.name == name))

    def add_sensor(
        self, farm_id: int, sensor_type_id: int, serial_number: str
    ) -> Sensor:
        sensor = Sensor(
            farm_id=farm_id,
            sensor_type_id=sensor_type_id,
            serial_number=serial_number,
        )
        self.session.add(sensor)
        self._commit()
        return sensor

    def update_sensor(self, sensor: Sensor, changes: dict[str, Any]) -> Sensor:
        for column, value in changes.items():
            setattr(sensor, column, value)
        self._commit()
        return sensor

    def delete_sensor(self, sensor: Sensor) -> None:
        sensor.is_deleted = True
        self._commit()

    def _commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise_conflict(error, UNIQUE_RULES)


def get_sensor_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SensorRepository:
    return SensorRepository(session)
