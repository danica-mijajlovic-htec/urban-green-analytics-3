from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.authorization import Access, FarmScope
from api.data_access.scope import in_scope
from api.db import get_session
from api.models import Crop, Farm, Harvest, QualityGrade
from api.routers.permissions import CurrentPrincipal

REFERENCE_MODELS: dict[str, Any] = {
    "farm": Farm,
    "crop": Crop,
    "quality_grade": QualityGrade,
}

SORT_COLUMNS = {
    "harvested_at": Harvest.harvested_at,
    "weight_kg": Harvest.weight_kg,
    "created_at": Harvest.created_at,
}


class HarvestRepository:
    def __init__(self, session: Session, *, scope: FarmScope):
        self.session = session
        # The farms the caller may read; every query stays inside them.
        self.scope = scope

    def list_harvests(
        self,
        *,
        limit: int,
        offset: int,
        farm_id: int | None,
        crop_id: int | None,
        quality_grade_id: int | None,
        harvested_from: int | None,
        harvested_to: int | None,
        sort: str,
    ) -> tuple[list[Harvest], int]:
        conditions = [
            Harvest.is_deleted.is_(False),
            *in_scope(Harvest.farm_id, self.scope),
        ]
        if farm_id is not None:
            conditions.append(Harvest.farm_id == farm_id)
        if crop_id is not None:
            conditions.append(Harvest.crop_id == crop_id)
        if quality_grade_id is not None:
            conditions.append(Harvest.quality_grade_id == quality_grade_id)
        if harvested_from is not None:
            conditions.append(Harvest.harvested_at >= harvested_from)
        if harvested_to is not None:
            conditions.append(Harvest.harvested_at <= harvested_to)

        total = self.session.scalar(select(func.count(Harvest.id)).where(*conditions))
        harvests = self.session.scalars(
            self._select_harvests()
            .where(*conditions)
            .order_by(*_order_by(sort))
            .limit(limit)
            .offset(offset)
        ).all()
        return list(harvests), total or 0

    def get_harvest(self, harvest_id: int) -> Harvest | None:
        return self.session.scalar(
            self._select_harvests().where(
                Harvest.id == harvest_id,
                Harvest.is_deleted.is_(False),
                *in_scope(Harvest.farm_id, self.scope),
            )
        )

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        model = REFERENCE_MODELS[kind]
        conditions = [model.id == ref_id]
        if kind == "farm":
            # A farm the caller can't see doesn't exist for them.
            conditions += in_scope(Farm.id, self.scope)
        found = self.session.scalar(select(model.id).where(*conditions))
        return found is not None

    def add_harvest(self, values: dict[str, Any]) -> Harvest | None:
        harvest = Harvest(**values)
        self.session.add(harvest)
        self.session.commit()
        return self.get_harvest(harvest.id)

    def update_harvest(self, harvest_id: int, values: dict[str, Any]) -> Harvest | None:
        harvest = self.get_harvest(harvest_id)
        if harvest is None:
            return None
        for field, value in values.items():
            setattr(harvest, field, value)
        self.session.commit()
        self.session.expire(harvest)
        return self.get_harvest(harvest_id)

    def soft_delete_harvest(self, harvest_id: int, now: int) -> None:
        harvest = self.get_harvest(harvest_id)
        if harvest is None:
            return
        harvest.is_deleted = True
        harvest.updated_at = now
        self.session.commit()

    def _select_harvests(self):
        return (
            select(Harvest)
            .options(
                joinedload(Harvest.farm),
                joinedload(Harvest.crop),
                joinedload(Harvest.quality_grade),
            )
            .execution_options(include_deleted=True)
        )


def _order_by(sort: str) -> tuple:
    descending = sort.startswith("-")
    column = SORT_COLUMNS[sort.lstrip("-")]
    if descending:
        return column.desc(), Harvest.id.desc()
    return column.asc(), Harvest.id.asc()


def get_harvest_repository(
    session: Annotated[Session, Depends(get_session)],
    principal: CurrentPrincipal,
) -> HarvestRepository:
    return HarvestRepository(
        session, scope=principal.farms_for("harvests", Access.READ)
    )
