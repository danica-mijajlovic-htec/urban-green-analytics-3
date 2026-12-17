from typing import Annotated, Any, Literal

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.models import Crop, Farm, Harvest, QualityGrade

REFERENCE_MODELS: dict[str, Any] = {
    "quality_grade": QualityGrade,
    "farm": Farm,
    "crop": Crop,
}


class HarvestRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_harvests(
        self,
        *,
        limit: int,
        offset: int,
        farm_id: int | None = None,
        crop_id: int | None = None,
        quality_grade_id: int | None = None,
        harvested_from: int | None = None,
        harvested_to: int | None = None,
        sort_by: Literal[
            "id", "harvested_at", "created_at", "weight_kg"
        ] = "harvested_at",
        sort_order: Literal["asc", "desc"] = "desc",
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

        sort_columns = {
            "id": Harvest.id,
            "harvested_at": Harvest.harvested_at,
            "created_at": Harvest.created_at,
            "weight_kg": Harvest.weight_kg,
        }

        sort_column = sort_columns[sort_by]

        if sort_order == "asc":
            ordering = [sort_column.asc()]
            if sort_by != "id":
                ordering.append(Harvest.id.asc())
        else:
            ordering = [sort_column.desc()]
            if sort_by != "id":
                ordering.append(Harvest.id.desc())

        total = self.session.scalar(
            select(func.count(Harvest.id)).where(
                Harvest.is_deleted.is_(False),
                *conditions,
            )
        )

        harvests = self.session.scalars(
            self._select_harvests()
            .where(*conditions)
            .order_by(*ordering)
            .limit(limit)
            .offset(offset)
        ).all()

        return list(harvests), total or 0

    def get_harvest(self, harvest_id: int) -> Harvest | None:
        return self.session.scalar(
            self._select_harvests().where(Harvest.id == harvest_id)
        )

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        model = REFERENCE_MODELS[kind]

        return (
            self.session.scalar(
                select(model.id).where(
                    model.id == ref_id,
                    model.is_deleted.is_(False),
                )
            )
            is not None
        )

    def add_harvest(self, values: dict[str, Any]) -> Harvest:
        harvest = Harvest(**values)

        self.session.add(harvest)
        self.session.commit()

        result = self.get_harvest(harvest.id)

        if result is None:
            raise RuntimeError("Created harvest could not be loaded.")

        return result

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
        # Keep historical references, even when they are deleted.
        return (
            select(Harvest)
            .where(Harvest.is_deleted.is_(False))
            .options(
                joinedload(Harvest.farm),
                joinedload(Harvest.crop),
                joinedload(Harvest.quality_grade),
            )
            .execution_options(
                include_deleted=True,
                populate_existing=True,
            )
        )


def get_harvest_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HarvestRepository:
    return HarvestRepository(session)
