from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.common import commit_or_raise, flush_or_raise
from api.db import get_session
from api.models import CommonColumns, Farm, Sensor, SensorType
from api.pagination import PageParams
from api.schemas.sensors import SensorFilters

_RELATED = (joinedload(Sensor.farm), joinedload(Sensor.sensor_type))

# The service names a reference; only this layer knows its table.
# Deleted farms are hidden, so a sensor can't be added to one.
_REFERENCE_TABLES: dict[str, type[CommonColumns]] = {
    "farm": Farm,
    "sensor_type": SensorType,
}


def _apply_filters(query: Select, filters: SensorFilters) -> Select:
    if filters.farm_id is not None:
        query = query.where(Sensor.farm_id == filters.farm_id)
    if filters.sensor_type_id is not None:
        query = query.where(Sensor.sensor_type_id == filters.sensor_type_id)
    if filters.serial_number:
        query = query.where(
            Sensor.serial_number.icontains(filters.serial_number, autoescape=True)
        )
    return query


class SensorRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(
        self, filters: SensorFilters, page: PageParams
    ) -> tuple[list[Sensor], int]:
        total = self.session.scalar(
            _apply_filters(select(func.count(Sensor.id)), filters)
        )
        sensors = self.session.scalars(
            _apply_filters(select(Sensor).options(*_RELATED), filters)
            .order_by(Sensor.id)
            .limit(page.limit)
            .offset(page.offset)
        ).all()
        return list(sensors), total or 0

    def get(self, sensor_id: int) -> Sensor | None:
        return self.session.scalars(
            select(Sensor).options(*_RELATED).where(Sensor.id == sensor_id)
        ).first()

    def serial_taken(self, serial: str, exclude_id: int | None = None) -> bool:
        # Deleted sensors count too: the database keeps serials unique.
        query = (
            select(Sensor.id)
            .where(Sensor.serial_number == serial)
            .execution_options(include_deleted=True)
        )
        if exclude_id is not None:
            query = query.where(Sensor.id != exclude_id)
        return self.session.scalar(query.limit(1)) is not None

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        table = _REFERENCE_TABLES[kind]
        return (
            self.session.scalar(select(table.id).where(table.id == ref_id)) is not None
        )

    def create(self, values: dict[str, Any]) -> int:
        sensor = Sensor(**values)
        self.session.add(sensor)
        flush_or_raise(self.session)  # assigns the id
        return sensor.id

    def update(self, sensor_id: int, changes: dict[str, Any]) -> None:
        sensor = self.get(sensor_id)
        for field, value in changes.items():
            setattr(sensor, field, value)

    def mark_deleted(self, sensor_id: int) -> None:
        self.session.execute(
            update(Sensor).where(Sensor.id == sensor_id).values(is_deleted=True)
        )

    def commit(self) -> None:
        commit_or_raise(self.session)


def get_sensor_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SensorRepository:
    return SensorRepository(session)
