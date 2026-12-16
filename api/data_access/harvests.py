from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.models import Crop, Farm, Harvest, QualityGrade

SORTS = {
    "-harvested_at": (Harvest.harvested_at.desc(), Harvest.id.desc()),
    "harvested_at": (Harvest.harvested_at.asc(), Harvest.id.asc()),
    "-weight_kg": (Harvest.weight_kg.desc(), Harvest.id.desc()),
    "weight_kg": (Harvest.weight_kg.asc(), Harvest.id.asc()),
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
    ) -> tuple[list[Harvest], int]:
        conditions = []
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
            .order_by(*SORTS[sort])
            .limit(limit)
            .offset(offset)
        ).all()
        return list(harvests), total or 0

    def get_harvest(self, harvest_id: int) -> Harvest | None:
        return self.session.scalar(
            self._select_harvests().where(Harvest.id == harvest_id)
        )

    def farm_exists(self, farm_id: int) -> bool:
        return self._exists(Farm, farm_id)

    def crop_exists(self, crop_id: int) -> bool:
        return self._exists(Crop, crop_id)

    def quality_grade_exists(self, quality_grade_id: int) -> bool:
        return self._exists(QualityGrade, quality_grade_id)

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
        return self.get_harvest(harvest_id)

    def soft_delete_harvest(self, harvest_id: int, now: int) -> None:
        harvest = self.get_harvest(harvest_id)
        if harvest is None:
            return
        harvest.is_deleted = True
        harvest.updated_at = now
        self.session.commit()

    def _exists(self, model, row_id: int) -> bool:
        found = self.session.scalar(select(model.id).where(model.id == row_id))
        return found is not None

    def _select_harvests(self):
        # Harvests stay as history: a deleted farm, crop or grade
        # still loads with them. The global filter is switched off
        # and applied to the harvest alone.
        return (
            select(Harvest)
            .options(
                joinedload(Harvest.farm),
                joinedload(Harvest.crop),
                joinedload(Harvest.quality_grade),
            )
            .where(Harvest.is_deleted.is_(False))
            .execution_options(include_deleted=True)
        )


def get_harvest_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HarvestRepository:
    return HarvestRepository(session)
