from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.models import Crop, Farm, Harvest, QualityGrade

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
    def __init__(self, session: Session):
        self.session = session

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
        farm_ids: frozenset[int] | None,
    ) -> tuple[list[Harvest], int]:
        conditions = [Harvest.is_deleted.is_(False)]
        if farm_ids is not None:
            conditions.append(Harvest.farm_id.in_(farm_ids))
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

    def get_harvest(
        self, harvest_id: int, *, farm_ids: frozenset[int] | None
    ) -> Harvest | None:
        conditions = [Harvest.id == harvest_id, Harvest.is_deleted.is_(False)]
        if farm_ids is not None:
            conditions.append(Harvest.farm_id.in_(farm_ids))
        return self.session.scalar(self._select_harvests().where(*conditions))

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        model = REFERENCE_MODELS[kind]
        return (
            self.session.scalar(select(model.id).where(model.id == ref_id)) is not None
        )

    def add_harvest(self, values: dict[str, Any]) -> Harvest | None:
        harvest = Harvest(**values)
        self.session.add(harvest)
        self.session.commit()
        return self.get_harvest(harvest.id, farm_ids=None)

    def update_harvest(self, harvest_id: int, values: dict[str, Any]) -> Harvest | None:
        harvest = self.get_harvest(harvest_id, farm_ids=None)
        if harvest is None:
            return None
        for field, value in values.items():
            setattr(harvest, field, value)
        self.session.commit()
        self.session.expire(harvest)
        return self.get_harvest(harvest.id, farm_ids=None)

    def soft_delete_harvest(self, harvest_id: int, now: int) -> None:
        harvest = self.get_harvest(harvest_id, farm_ids=None)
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
) -> HarvestRepository:
    return HarvestRepository(session)
