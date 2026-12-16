from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.data_access.models.base import BaseModel
from api.data_access.models.reference import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    SensorType,
)


class ReferenceRepository:
    """Provide read access to reference data."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _list_page[T: BaseModel](
        self,
        model: type[T],
        limit: int,
        offset: int,
    ) -> tuple[list[T], int]:
        """Return active reference rows and their total count."""
        count_statement = select(func.count(model.id))
        total = self.session.execute(count_statement).scalar_one()

        statement = select(model).order_by(model.id).limit(limit).offset(offset)

        rows = list(self.session.scalars(statement).all())

        return rows, total

    def list_cities(self, limit: int, offset: int) -> tuple[list[City], int]:
        return self._list_page(City, limit, offset)

    def list_infrastructure_types(
        self, limit: int, offset: int
    ) -> tuple[list[InfrastructureType], int]:
        return self._list_page(InfrastructureType, limit, offset)

    def list_growing_system_types(
        self, limit: int, offset: int
    ) -> tuple[list[GrowingSystemType], int]:
        return self._list_page(GrowingSystemType, limit, offset)

    def list_sensor_types(
        self, limit: int, offset: int
    ) -> tuple[list[SensorType], int]:
        return self._list_page(SensorType, limit, offset)

    def list_crop_categories(
        self, limit: int, offset: int
    ) -> tuple[list[CropCategory], int]:
        return self._list_page(CropCategory, limit, offset)
