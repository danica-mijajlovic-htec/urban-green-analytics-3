from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from api.data_access.integrity import raise_conflict
from api.data_access.models import Crop, CropCategory
from api.db import get_session

UNIQUE_RULES = {"crops_name_key": "A crop with this name already exists."}


class CropRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_crops(
        self, limit: int, offset: int, category_id: int | None
    ) -> tuple[Sequence[Crop], int]:
        conditions = []
        if category_id is not None:
            conditions.append(Crop.crop_category_id == category_id)

        rows = self.session.scalars(
            select(Crop)
            .where(*conditions)
            .options(joinedload(Crop.category))
            .order_by(Crop.id)
            .limit(limit)
            .offset(offset)
        ).all()
        total = self.session.scalar(
            select(func.count()).select_from(Crop).where(*conditions)
        )
        return rows, total or 0

    def get_crop(self, crop_id: int) -> Crop | None:
        return self.session.get(Crop, crop_id, options=[joinedload(Crop.category)])

    def find_category_id(self, name: str) -> int | None:
        return self.session.scalar(
            select(CropCategory.id).where(CropCategory.name == name)
        )

    def add_crop(self, name: str, category_id: int, description: str) -> Crop:
        crop = Crop(name=name, crop_category_id=category_id, description=description)
        self.session.add(crop)
        self._commit()
        return crop

    def update_crop(self, crop: Crop, changes: dict[str, Any]) -> Crop:
        for column, value in changes.items():
            setattr(crop, column, value)
        self._commit()
        return crop

    def delete_crop(self, crop: Crop) -> None:
        crop.is_deleted = True
        self._commit()

    def _commit(self) -> None:
        try:
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise_conflict(error, UNIQUE_RULES)


def get_crop_repository(
    session: Annotated[Session, Depends(get_session)],
) -> CropRepository:
    return CropRepository(session)
