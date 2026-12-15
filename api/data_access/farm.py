from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.data_access.integrity import raise_conflict
from api.data_access.models import (
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Sensor,
)
from api.db import get_session

UNIQUE_RULES = {"farms_name_key": "A farm with this name already exists."}

FARM_RELATIONS = (
    joinedload(Farm.city),
    joinedload(Farm.infrastructure_type),
    joinedload(Farm.growing_system_type),
)


class FarmRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_farms(
        self, limit: int, offset: int, city_id: int | None
    ) -> tuple[Sequence[Farm], int]:
        conditions = []
        if city_id is not None:
            conditions.append(Farm.city_id == city_id)

        rows = self.session.scalars(
            select(Farm)
            .where(*conditions)
            .options(*FARM_RELATIONS)
            .order_by(Farm.id)
            .limit(limit)
            .offset(offset)
        ).all()
        total = self.session.scalar(
            select(func.count()).select_from(Farm).where(*conditions)
        )
        return rows, total or 0

    def get_farm(self, farm_id: int) -> Farm | None:
        return self.session.get(Farm, farm_id, options=FARM_RELATIONS)

    def city_exists(self, city_id: int) -> bool:
        return self.session.get(City, city_id) is not None

    def find_infrastructure_type_id(self, name: str) -> int | None:
        return self.session.scalar(
            select(InfrastructureType.id).where(InfrastructureType.name == name)
        )

    def find_growing_system_type_id(self, name: str) -> int | None:
        return self.session.scalar(
            select(GrowingSystemType.id).where(GrowingSystemType.name == name)
        )

    def add_farm(self, values: dict[str, Any]) -> Farm:
        farm = Farm(**values)
        self.session.add(farm)
        self._commit()
        return farm

    def update_farm(self, farm: Farm, changes: dict[str, Any]) -> Farm:
        for column, value in changes.items():
            setattr(farm, column, value)
        self._commit()
        return farm

    def delete_farm(self, farm: Farm) -> None:
        farm.is_deleted = True
        self.session.execute(
            update(Sensor)
            .where(Sensor.farm_id == farm.id, Sensor.is_deleted.is_(False))
            .values(is_deleted=True)
        )
        self._commit()

    def _commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise_conflict(error, UNIQUE_RULES)


def get_farm_repository(
    session: Annotated[Session, Depends(get_session)],
) -> FarmRepository:
    return FarmRepository(session)
