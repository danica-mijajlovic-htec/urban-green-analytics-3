from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.data_access.models import Crop, Farm, Harvest, QualityGrade
from api.db import get_session

HARVEST_RELATIONS = (
    joinedload(Harvest.farm),
    joinedload(Harvest.crop),
    joinedload(Harvest.quality_grade),
)

SORTS = {
    "-harvested_at": (Harvest.harvested_at.desc(), Harvest.id.desc()),
    "harvested_at": (Harvest.harvested_at.asc(), Harvest.id.asc()),
    "-weight_kg": (Harvest.weight_kg.desc(), Harvest.id.desc()),
    "weight_kg": (Harvest.weight_kg.asc(), Harvest.id.asc()),
}


class HarvestRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_harvests(
        self,
        *,
        limit: int,
        offset: int,
        sort: str,
        farm_id: int | None = None,
        crop_id: int | None = None,
        quality_grade_id: int | None = None,
        harvested_from: int | None = None,
        harvested_to: int | None = None,
    ) -> tuple[Sequence[Harvest], int]:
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

        rows = self.session.scalars(
            select(Harvest)
            .where(*conditions)
            .options(*HARVEST_RELATIONS)
            .order_by(*SORTS[sort])
            .limit(limit)
            .offset(offset)
        ).all()
        total = self.session.scalar(
            select(func.count()).select_from(Harvest).where(*conditions)
        )
        return rows, total or 0

    def get_harvest(self, harvest_id: int) -> Harvest | None:
        return self.session.get(Harvest, harvest_id, options=HARVEST_RELATIONS)

    def farm_exists(self, farm_id: int) -> bool:
        return self.session.get(Farm, farm_id) is not None

    def crop_exists(self, crop_id: int) -> bool:
        return self.session.get(Crop, crop_id) is not None

    def find_quality_grade_id(self, name: str) -> int | None:
        return self.session.scalar(
            select(QualityGrade.id).where(QualityGrade.name == name)
        )

    def add_harvest(self, values: dict[str, Any]) -> Harvest:
        harvest = Harvest(**values)
        self.session.add(harvest)
        self.session.commit()
        return harvest

    def update_harvest(self, harvest: Harvest, changes: dict[str, Any]) -> Harvest:
        for column, value in changes.items():
            setattr(harvest, column, value)
        self.session.commit()
        return harvest

    def delete_harvest(self, harvest: Harvest) -> None:
        harvest.is_deleted = True
        self.session.commit()


def get_harvest_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HarvestRepository:
    return HarvestRepository(session)
