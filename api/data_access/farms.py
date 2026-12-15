from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.pagination import fetch_page
from api.db import get_session
from api.models import City, Farm, GrowingSystemType, InfrastructureType, Sensor

# the response shows these, loading in the same query as the farms
WITH_RELATED = (
    joinedload(Farm.city),
    joinedload(Farm.infrastructure_type),
    joinedload(Farm.growing_system_type),
)


class FarmRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_farms(self, limit: int, offset: int, city_id: int | None):
        filters = []
        if city_id is not None:
            filters.append(Farm.city_id == city_id)
        return fetch_page(
            self.session, Farm, limit, offset, *filters, options=WITH_RELATED
        )

    def get_farm(self, farm_id: int):
        stmt = select(Farm).options(*WITH_RELATED).where(Farm.id == farm_id)
        return self.session.scalar(stmt)

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        stmt = select(Farm.id).where(Farm.name == name)
        if exclude_id is not None:
            stmt = stmt.where(Farm.id != exclude_id)
        # deleted farms keep their name (they count here)
        stmt = stmt.limit(1).execution_options(include_deleted=True)
        return self.session.scalar(stmt) is not None

    def city_exists(self, city_id: int) -> bool:
        return self._exists(City, city_id)

    def infrastructure_type_exists(self, type_id: int) -> bool:
        return self._exists(InfrastructureType, type_id)

    def growing_system_type_exists(self, type_id: int) -> bool:
        return self._exists(GrowingSystemType, type_id)

    def create_farm(self, values: dict[str, Any]) -> int:
        farm_id = self.session.scalar(insert(Farm).values(**values).returning(Farm.id))
        self.session.commit()
        return farm_id

    def update_farm(self, farm_id: int, changes: dict[str, Any]) -> None:
        self.session.execute(update(Farm).where(Farm.id == farm_id).values(**changes))
        self.session.commit()

    def delete_farm(self, farm_id: int, now: int) -> None:
        # one transaction keeps sensors hidden after farm deletion
        self.session.execute(
            update(Farm)
            .where(Farm.id == farm_id)
            .values(is_deleted=True, updated_at=now)
        )
        # sensors that were already deleted keep their own updated_at
        self.session.execute(
            update(Sensor)
            .where(Sensor.farm_id == farm_id, Sensor.is_deleted.is_(False))
            .values(is_deleted=True, updated_at=now)
        )
        self.session.commit()

    def _exists(self, model: type, row_id: int) -> bool:
        return (
            self.session.scalar(select(model.id).where(model.id == row_id)) is not None
        )


def get_farm_repository(
    session: Annotated[Session, Depends(get_session)],
) -> FarmRepository:
    return FarmRepository(session)
