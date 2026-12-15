from typing import Annotated

from fastapi import Depends
from sqlalchemy import Select, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.errors import ConflictError
from api.models import CommonColumns, Farm, Sensor
from api.pagination import PageParams
from api.schemas.farms import FarmFilters

_RELATED = (
    joinedload(Farm.city),
    joinedload(Farm.infrastructure_type),
    joinedload(Farm.growing_system_type),
)


def _apply_filters(query: Select, filters: FarmFilters) -> Select:
    if filters.name:
        query = query.where(Farm.name.icontains(filters.name, autoescape=True))
    if filters.city_id is not None:
        query = query.where(Farm.city_id == filters.city_id)
    if filters.infrastructure_type_id is not None:
        query = query.where(
            Farm.infrastructure_type_id == filters.infrastructure_type_id
        )
    if filters.growing_system_type_id is not None:
        query = query.where(
            Farm.growing_system_type_id == filters.growing_system_type_id
        )
    return query


class FarmRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(self, filters: FarmFilters, page: PageParams) -> tuple[list[Farm], int]:
        total = self.session.scalar(
            _apply_filters(select(func.count(Farm.id)), filters)
        )
        farms = self.session.scalars(
            _apply_filters(select(Farm).options(*_RELATED), filters)
            .order_by(Farm.id)
            .limit(page.limit)
            .offset(page.offset)
        ).all()
        return list(farms), total or 0

    def get(self, farm_id: int) -> Farm | None:
        return self.session.scalars(
            select(Farm).options(*_RELATED).where(Farm.id == farm_id)
        ).first()

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        # Deleted farms count too: the database keeps their names unique
        query = (
            select(Farm.id)
            .where(Farm.name == name)
            .execution_options(include_deleted=True)
        )
        if exclude_id is not None:
            query = query.where(Farm.id != exclude_id)
        return self.session.scalar(query.limit(1)) is not None

    def reference_exists(self, model: type[CommonColumns], ref_id: int) -> bool:
        return (
            self.session.scalar(select(model.id).where(model.id == ref_id)) is not None
        )

    def add(self, farm: Farm) -> None:
        self.session.add(farm)

    def mark_deleted(self, farm: Farm) -> None:
        farm.is_deleted = True

    def mark_sensors_deleted(self, farm_id: int) -> None:
        self.session.execute(
            update(Sensor)
            .where(Sensor.farm_id == farm_id, Sensor.is_deleted.is_(False))
            .values(is_deleted=True)
        )

    def commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("The change conflicts with existing data.") from exc


def get_farm_repository(
    session: Annotated[Session, Depends(get_session)],
) -> FarmRepository:
    return FarmRepository(session)
