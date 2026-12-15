from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.pagination import fetch_page
from api.db import get_session
from api.models import Farm, Sensor, SensorType


class SensorRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_sensors(
        self, limit: int, offset: int, farm_id: int | None, sensor_type_id: int | None
    ):
        filters = []
        if farm_id is not None:
            filters.append(Sensor.farm_id == farm_id)
        if sensor_type_id is not None:
            filters.append(Sensor.sensor_type_id == sensor_type_id)
        return fetch_page(
            self.session,
            Sensor,
            limit,
            offset,
            *filters,
            options=[joinedload(Sensor.sensor_type)],
        )

    def get_sensor(self, sensor_id: int):
        stmt = (
            select(Sensor)
            .options(joinedload(Sensor.sensor_type))
            .where(Sensor.id == sensor_id)
        )
        return self.session.scalar(stmt)

    def serial_number_taken(
        self, serial_number: str, exclude_id: int | None = None
    ) -> bool:
        stmt = select(Sensor.id).where(Sensor.serial_number == serial_number)
        if exclude_id is not None:
            stmt = stmt.where(Sensor.id != exclude_id)
        # deleted sensors keep their serial number (they count here)
        stmt = stmt.limit(1).execution_options(include_deleted=True)
        return self.session.scalar(stmt) is not None

    def farm_exists(self, farm_id: int) -> bool:
        return self._exists(Farm, farm_id)

    def sensor_type_exists(self, type_id: int) -> bool:
        return self._exists(SensorType, type_id)

    def create_sensor(self, values: dict[str, Any]) -> int:
        sensor_id = self.session.scalar(
            insert(Sensor).values(**values).returning(Sensor.id)
        )
        self.session.commit()
        return sensor_id

    def update_sensor(self, sensor_id: int, changes: dict[str, Any]) -> None:
        self.session.execute(
            update(Sensor).where(Sensor.id == sensor_id).values(**changes)
        )
        self.session.commit()

    def _exists(self, model: type, row_id: int) -> bool:
        return (
            self.session.scalar(select(model.id).where(model.id == row_id)) is not None
        )


def get_sensor_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SensorRepository:
    return SensorRepository(session)
