from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    QualityGrade,
    SensorType,
)

MODELS: dict[str, Any] = {
    "sensor-types": SensorType,
    "crop-categories": CropCategory,
    "infrastructure-types": InfrastructureType,
    "growing-system-types": GrowingSystemType,
    "cities": City,
    "quality-grades": QualityGrade,
}


class ReferenceRepository:
    def __init__(self, session: Session):
        self.session = session

    def list_reference(
        self, kind: str, *, limit: int, offset: int
    ) -> tuple[list[Any], int]:
        model = MODELS[kind]
        condition = model.is_deleted.is_(False)

        total = self.session.scalar(select(func.count(model.id)).where(condition))

        rows = self.session.scalars(
            select(model)
            .where(condition)
            .order_by(model.name, model.id)
            .limit(limit)
            .offset(offset)
        ).all()

        return list(rows), total or 0


def get_reference_repository(
    session: Annotated[Session, Depends(get_session)],
) -> ReferenceRepository:
    return ReferenceRepository(session)
