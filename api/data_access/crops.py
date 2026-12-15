from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session, joinedload

from api.data_access.pagination import fetch_page
from api.db import get_session
from api.models import Crop, CropCategory


class CropRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_crops(self, limit: int, offset: int, crop_category_id: int | None):
        filters = []
        if crop_category_id is not None:
            filters.append(Crop.crop_category_id == crop_category_id)
        return fetch_page(
            self.session,
            Crop,
            limit,
            offset,
            *filters,
            options=[joinedload(Crop.crop_category)],
        )

    def get_crop(self, crop_id: int):
        stmt = (
            select(Crop)
            .options(joinedload(Crop.crop_category))
            .where(Crop.id == crop_id)
        )
        return self.session.scalar(stmt)

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        stmt = select(Crop.id).where(Crop.name == name)
        if exclude_id is not None:
            stmt = stmt.where(Crop.id != exclude_id)
        # deleted crops keep their name, so they count here
        stmt = stmt.limit(1).execution_options(include_deleted=True)
        return self.session.scalar(stmt) is not None

    def category_exists(self, category_id: int) -> bool:
        stmt = select(CropCategory.id).where(CropCategory.id == category_id)
        return self.session.scalar(stmt) is not None

    def create_crop(self, values: dict[str, Any]) -> int:
        crop_id = self.session.scalar(insert(Crop).values(**values).returning(Crop.id))
        self.session.commit()
        return crop_id

    def update_crop(self, crop_id: int, changes: dict[str, Any]) -> None:
        self.session.execute(update(Crop).where(Crop.id == crop_id).values(**changes))
        self.session.commit()


def get_crop_repository(
    session: Annotated[Session, Depends(get_session)],
) -> CropRepository:
    return CropRepository(session)
