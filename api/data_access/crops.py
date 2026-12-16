from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.common import commit_or_raise, flush_or_raise
from api.db import get_session
from api.models import CommonColumns, Crop, CropCategory
from api.pagination import PageParams
from api.schemas.crops import CropFilters

_RELATED = (joinedload(Crop.crop_category),)

# The service names a reference; only this layer knows its table.
_REFERENCE_TABLES: dict[str, type[CommonColumns]] = {
    "crop_category": CropCategory,
}


def _apply_filters(query: Select, filters: CropFilters) -> Select:
    if filters.name:
        query = query.where(Crop.name.icontains(filters.name, autoescape=True))
    if filters.crop_category_id is not None:
        query = query.where(Crop.crop_category_id == filters.crop_category_id)
    return query


class CropRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(self, filters: CropFilters, page: PageParams) -> tuple[list[Crop], int]:
        total = self.session.scalar(
            _apply_filters(select(func.count(Crop.id)), filters)
        )
        crops = self.session.scalars(
            _apply_filters(select(Crop).options(*_RELATED), filters)
            .order_by(Crop.id)
            .limit(page.limit)
            .offset(page.offset)
        ).all()
        return list(crops), total or 0

    def get(self, crop_id: int) -> Crop | None:
        return self.session.scalars(
            select(Crop).options(*_RELATED).where(Crop.id == crop_id)
        ).first()

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        query = (
            select(Crop.id)
            .where(Crop.name == name)
            .execution_options(include_deleted=True)
        )
        if exclude_id is not None:
            query = query.where(Crop.id != exclude_id)
        return self.session.scalar(query.limit(1)) is not None

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        table = _REFERENCE_TABLES[kind]
        return (
            self.session.scalar(select(table.id).where(table.id == ref_id)) is not None
        )

    def create(self, values: dict[str, Any]) -> int:
        crop = Crop(**values)
        self.session.add(crop)
        flush_or_raise(self.session)  # assigns the id
        return crop.id

    def update(self, crop_id: int, changes: dict[str, Any]) -> None:
        crop = self.get(crop_id)
        for field, value in changes.items():
            setattr(crop, field, value)

    def mark_deleted(self, crop_id: int) -> None:
        self.session.execute(
            update(Crop).where(Crop.id == crop_id).values(is_deleted=True)
        )

    def commit(self) -> None:
        commit_or_raise(self.session)


def get_crop_repository(
    session: Annotated[Session, Depends(get_session)],
) -> CropRepository:
    return CropRepository(session)
