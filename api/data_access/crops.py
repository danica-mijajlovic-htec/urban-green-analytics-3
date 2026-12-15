from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.db import get_session
from api.models import Crop, CropCategory  # , Harvest


class CropRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_crops(
        self,
        *,
        limit: int,
        offset: int,
        category_id: int | None,
        name: str | None,
    ) -> tuple[list[Crop], int]:
        conditions = []
        if category_id is not None:
            conditions.append(Crop.crop_category_id == category_id)
        if name is not None:
            conditions.append(Crop.name.icontains(name, autoescape=True))
        total = self.session.scalar(select(func.count(Crop.id)).where(*conditions))
        crops = self.session.scalars(
            self._select_crops()
            .where(*conditions)
            .order_by(Crop.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(crops), total or 0

    def get_crop(self, crop_id: int) -> Crop | None:
        return self.session.scalar(self._select_crops().where(Crop.id == crop_id))

    def find_crop_by_name(self, name: str) -> Crop | None:
        return self.session.scalar(
            select(Crop)
            .where(Crop.name == name)
            .execution_options(include_deleted=True)
        )

    def category_exists(self, category_id: int) -> bool:
        found = self.session.scalar(
            select(CropCategory.id).where(CropCategory.id == category_id)
        )
        return found is not None

    def add_crop(self, values: dict[str, Any]) -> Crop | None:
        crop = Crop(**values)
        self.session.add(crop)
        self.session.commit()
        return self.get_crop(crop.id)

    def update_crop(self, crop_id: int, values: dict[str, Any]) -> Crop | None:
        crop = self.get_crop(crop_id)
        if crop is None:
            return None
        for field, value in values.items():
            setattr(crop, field, value)
        self.session.commit()
        return self.get_crop(crop_id)

    def soft_delete_crop(self, crop_id: int, now: int) -> None:
        crop = self.get_crop(crop_id)
        if crop is None:
            return
        crop.is_deleted = True
        crop.updated_at = now
        self.session.commit()

    def _select_crops(self):
        return select(Crop).options(joinedload(Crop.crop_category))


def get_crop_repository(
    session: Annotated[Session, Depends(get_session)],
) -> CropRepository:
    return CropRepository(session)
