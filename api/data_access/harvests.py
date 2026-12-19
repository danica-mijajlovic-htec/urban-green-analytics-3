from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from api.authorization_types import FarmScope
from api.data_access.scope import farm_scope_condition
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
        farm_scope: FarmScope,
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
            farm_scope_condition(Harvest.farm_id, farm_scope),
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

    def get_harvest(self, harvest_id: int, *, farm_scope: FarmScope) -> Harvest | None:
        return self.session.scalar(
            self._select_harvests().where(
                Harvest.id == harvest_id,
                Harvest.is_deleted.is_(False),
                farm_scope_condition(Harvest.farm_id, farm_scope),
            )
        )

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        model = REFERENCE_MODELS[kind]
        return (
            self.session.scalar(select(model.id).where(model.id == ref_id)) is not None
        )

    def add_harvest(
        self,
        values: dict[str, Any],
        *,
        farm_scope: FarmScope,
    ) -> Harvest | None:
        if farm_scope is not None and values["farm_id"] not in farm_scope:
            return None

        harvest = Harvest(**values)
        self.session.add(harvest)
        self.session.commit()

        return self.get_harvest(harvest.id, farm_scope=farm_scope)

    def update_harvest(
        self,
        harvest_id: int,
        values: dict[str, Any],
        *,
        farm_scope: FarmScope,
    ) -> Harvest | None:
        if (
            "farm_id" in values
            and farm_scope is not None
            and values["farm_id"] not in farm_scope
        ):
            return None

        statement = (
            update(Harvest)
            .where(
                Harvest.id == harvest_id,
                Harvest.is_deleted.is_(False),
                farm_scope_condition(Harvest.farm_id, farm_scope),
            )
            .values(**values)
            .returning(Harvest.id)
            .execution_options(synchronize_session=False)
        )

        updated_id = self.session.scalar(statement)

        if updated_id is None:
            return None

        self.session.commit()

        return self.get_harvest(updated_id, farm_scope=farm_scope)

    def soft_delete_harvest(
        self,
        harvest_id: int,
        now: int,
        *,
        farm_scope: FarmScope,
    ) -> bool:
        statement = (
            update(Harvest)
            .where(
                Harvest.id == harvest_id,
                Harvest.is_deleted.is_(False),
                farm_scope_condition(Harvest.farm_id, farm_scope),
            )
            .values(is_deleted=True, updated_at=now)
            .returning(Harvest.id)
            .execution_options(synchronize_session=False)
        )

        deleted_id = self.session.scalar(statement)

        if deleted_id is None:
            return False

        self.session.commit()
        return True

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
