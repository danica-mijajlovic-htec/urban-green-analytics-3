from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from api.data_access.models.base import BaseModel


class NamedReferenceModel(BaseModel):
    """Common columns shared by named reference tables."""

    __abstract__ = True

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )


class City(BaseModel):
    """City available as a farm location."""

    __tablename__ = "cities"

    __table_args__ = (
        UniqueConstraint(
            "name",
            "region",
            "country",
            name="cities_name_region_country_key",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    region: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    country: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )


class InfrastructureType(NamedReferenceModel):
    """Type of infrastructure used by a farm."""

    __tablename__ = "infrastructure_types"


class GrowingSystemType(NamedReferenceModel):
    """Growing system used by a farm."""

    __tablename__ = "growing_system_types"


class CropCategory(NamedReferenceModel):
    """Category to which a crop belongs."""

    __tablename__ = "crop_categories"


class SensorType(NamedReferenceModel):
    """Sensor type and its expected measurement range."""

    __tablename__ = "sensor_types"

    __table_args__ = (
        CheckConstraint(
            "normal_min < normal_max",
            name="sensor_types_normal_range_check",
        ),
    )

    unit: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    normal_min: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    normal_max: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )
