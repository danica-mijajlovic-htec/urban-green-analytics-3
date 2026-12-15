from typing import Annotated

from fastapi import Depends
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.errors import ConflictError
from api.models import CommonColumns, Sensor
from api.pagination import PageParams
from api.schemas.sensors import SensorFilters

_RELATED = (joinedload(Sensor.farm), joinedload(Sensor.sensor_type))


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

    def reference_exists(self, model: type[CommonColumns], ref_id: int) -> bool:
        return (
            self.session.scalar(select(model.id).where(model.id == ref_id)) is not None
        )

    def add(self, sensor: Sensor) -> None:
        self.session.add(sensor)

    def mark_deleted(self, sensor: Sensor) -> None:
        sensor.is_deleted = True

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("The change conflicts with existing data.") from exc


def get_sensor_repository(
    session: Annotated[Session, Depends(get_session)],
) -> SensorRepository:
    return SensorRepository(session)
