from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from api.authorization import Access, FarmScope
from api.data_access.scope import in_scope
from api.db import get_session
from api.models import City, Farm, GrowingSystemType, InfrastructureType, Sensor
from api.routers.permissions import CurrentPrincipal

REFERENCE_MODELS: dict[str, Any] = {
    "city": City,
    "infrastructure_type": InfrastructureType,
    "growing_system_type": GrowingSystemType,
}


class FarmRepository:
    def __init__(self, session: Session, *, scope: FarmScope):
        self.session = session
        # The farms the caller may read; every query stays inside them.
        self.scope = scope

    def list_farms(
        self,
        *,
        limit: int,
        offset: int,
        city_id: int | None,
        infrastructure_type_id: int | None,
        growing_system_type_id: int | None,
        name: str | None,
    ) -> tuple[list[Farm], int]:
        conditions = [Farm.is_deleted.is_(False), *in_scope(Farm.id, self.scope)]
        if city_id is not None:
            conditions.append(Farm.city_id == city_id)
        if infrastructure_type_id is not None:
            conditions.append(Farm.infrastructure_type_id == infrastructure_type_id)
        if growing_system_type_id is not None:
            conditions.append(Farm.growing_system_type_id == growing_system_type_id)
        if name is not None:
            conditions.append(Farm.name.icontains(name, autoescape=True))
        total = self.session.scalar(select(func.count(Farm.id)).where(*conditions))
        farms = self.session.scalars(
            self._select_farms()
            .where(*conditions)
            .order_by(Farm.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(farms), total or 0

    def get_farm(self, farm_id: int) -> Farm | None:
        return self.session.scalar(
            self._select_farms().where(
                Farm.id == farm_id,
                Farm.is_deleted.is_(False),
                *in_scope(Farm.id, self.scope),
            )
        )

    def find_farm_by_name(self, name: str) -> Farm | None:
        return self.session.scalar(
            select(Farm)
            .where(Farm.name == name)
            .execution_options(include_deleted=True)
        )

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        model = REFERENCE_MODELS[kind]
        return (
            self.session.scalar(select(model.id).where(model.id == ref_id)) is not None
        )

    def add_farm(self, values: dict[str, Any]) -> Farm | None:
        farm = Farm(**values)
        self.session.add(farm)
        self.session.commit()
        return self.get_farm(farm.id)

    def update_farm(self, farm_id: int, values: dict[str, Any]) -> Farm | None:
        farm = self.get_farm(farm_id)
        if farm is None:
            return None
        for field, value in values.items():
            setattr(farm, field, value)
        self.session.commit()
        self.session.expire(farm)
        return self.get_farm(farm_id)

    def soft_delete_farm(self, farm_id: int, now: int) -> None:
        farm = self.get_farm(farm_id)
        if farm is None:
            return
        farm.is_deleted = True
        farm.updated_at = now
        # A bulk UPDATE skips ORM events, so updated_at is set here too.
        self.session.execute(
            update(Sensor)
            .where(Sensor.farm_id == farm_id, Sensor.is_deleted.is_(False))
            .values(is_deleted=True, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        self.session.commit()

    def _select_farms(self):
        return select(Farm).options(
            joinedload(Farm.city),
            joinedload(Farm.infrastructure_type),
            joinedload(Farm.growing_system_type),
        )


def get_farm_repository(
    session: Annotated[Session, Depends(get_session)],
    principal: CurrentPrincipal,
) -> FarmRepository:
    return FarmRepository(session, scope=principal.farms_for("farms", Access.READ))
