from collections.abc import Sequence
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.data_access.models import (
    City,
    CommonColumns,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    QualityGrade,
    SensorType,
)
from api.db import get_session


class ReferenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _page[M: CommonColumns](
        self, model: type[M], limit: int, offset: int
    ) -> tuple[Sequence[M], int]:
        rows = self.session.scalars(
            select(model).order_by(model.id).limit(limit).offset(offset)
        ).all()
        total = self.session.scalar(select(func.count()).select_from(model))
        return rows, total or 0

    def list_sensor_types(
        self, limit: int, offset: int
    ) -> tuple[Sequence[SensorType], int]:
        return self._page(SensorType, limit, offset)

    def list_crop_categories(
        self, limit: int, offset: int
    ) -> tuple[Sequence[CropCategory], int]:
        return self._page(CropCategory, limit, offset)

    def list_infrastructure_types(
        self, limit: int, offset: int
    ) -> tuple[Sequence[InfrastructureType], int]:
        return self._page(InfrastructureType, limit, offset)

    def list_growing_system_types(
        self, limit: int, offset: int
    ) -> tuple[Sequence[GrowingSystemType], int]:
        return self._page(GrowingSystemType, limit, offset)

    def list_cities(self, limit: int, offset: int) -> tuple[Sequence[City], int]:
        return self._page(City, limit, offset)

    def list_quality_grades(
        self, limit: int, offset: int
    ) -> tuple[Sequence[QualityGrade], int]:
        return self._page(QualityGrade, limit, offset)


def get_reference_repository(
    session: Annotated[Session, Depends(get_session)],
) -> ReferenceRepository:
    return ReferenceRepository(session)
