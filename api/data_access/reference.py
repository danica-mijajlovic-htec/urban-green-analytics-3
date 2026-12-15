from pydantic import BaseModel as PydanticModel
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
from api.schemas.reference import (
    CityResponse,
    CropCategoryResponse,
    GrowingSystemTypeResponse,
    InfrastructureTypeResponse,
    SensorTypeResponse,
)


class ReferenceRepository:
    """Provide read access to reference data."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _list_page[T: PydanticModel](
        self,
        model: type[BaseModel],
        schema: type[T],
        limit: int,
        offset: int,
    ) -> tuple[list[T], int]:
        """Return active reference values and their total count."""
        count_statement = select(func.count(model.id))
        total = self.session.execute(count_statement).scalar_one()

        statement = select(model).order_by(model.id).limit(limit).offset(offset)

        rows = self.session.scalars(statement).all()
        items = [schema.model_validate(row) for row in rows]

        return items, total

    def list_cities(self, limit: int, offset: int) -> tuple[list[CityResponse], int]:
        return self._list_page(City, CityResponse, limit, offset)

    def list_infrastructure_types(
        self, limit: int, offset: int
    ) -> tuple[list[InfrastructureTypeResponse], int]:
        return self._list_page(
            InfrastructureType,
            InfrastructureTypeResponse,
            limit,
            offset,
        )

    def list_growing_system_types(
        self, limit: int, offset: int
    ) -> tuple[list[GrowingSystemTypeResponse], int]:
        return self._list_page(
            GrowingSystemType,
            GrowingSystemTypeResponse,
            limit,
            offset,
        )

    def list_sensor_types(
        self, limit: int, offset: int
    ) -> tuple[list[SensorTypeResponse], int]:
        return self._list_page(SensorType, SensorTypeResponse, limit, offset)

    def list_crop_categories(
        self, limit: int, offset: int
    ) -> tuple[list[CropCategoryResponse], int]:
        return self._list_page(CropCategory, CropCategoryResponse, limit, offset)
