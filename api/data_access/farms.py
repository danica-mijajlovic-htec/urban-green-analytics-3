from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.common import commit_or_raise, flush_or_raise
from api.db import get_session
from api.models import (
    City,
    CommonColumns,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Sensor,
)
from api.pagination import PageParams
from api.schemas.farms import FarmFilters

# Load city and types in the same query as the farm (avoids N+1).
_RELATED = (
    joinedload(Farm.city),
    joinedload(Farm.infrastructure_type),
    joinedload(Farm.growing_system_type),
)

# The service names a reference; only this layer knows its table.
_REFERENCE_TABLES: dict[str, type[CommonColumns]] = {
    "city": City,
    "infrastructure_type": InfrastructureType,
    "growing_system_type": GrowingSystemType,
}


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
        query = (
            select(Farm.id)
            .where(Farm.name == name)
            .execution_options(include_deleted=True)
        )
        if exclude_id is not None:
            query = query.where(Farm.id != exclude_id)
        return self.session.scalar(query.limit(1)) is not None

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        table = _REFERENCE_TABLES[kind]
        return (
            self.session.scalar(select(table.id).where(table.id == ref_id)) is not None
        )

    def create(self, values: dict[str, Any]) -> int:
        farm = Farm(**values)
        self.session.add(farm)
        flush_or_raise(self.session)  # assigns the id
        return farm.id

    def update(self, farm_id: int, changes: dict[str, Any]) -> None:
        farm = self.get(farm_id)
        for field, value in changes.items():
            setattr(farm, field, value)

    def mark_deleted(self, farm_id: int) -> None:
        self.session.execute(
            update(Farm).where(Farm.id == farm_id).values(is_deleted=True)
        )

    def mark_sensors_deleted(self, farm_id: int) -> None:
        self.session.execute(
            update(Sensor)
            .where(Sensor.farm_id == farm_id, Sensor.is_deleted.is_(False))
            .values(is_deleted=True)
        )

    def commit(self) -> None:
        commit_or_raise(self.session)


def get_farm_repository(
    session: Annotated[Session, Depends(get_session)],
) -> FarmRepository:
    return FarmRepository(session)
