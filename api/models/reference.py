from decimal import Decimal

from sqlalchemy import Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base, CommonColumns


class City(CommonColumns, Base):
    __tablename__ = "cities"

    name: Mapped[str] = mapped_column(String(100))
    region: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))


class InfrastructureType(CommonColumns, Base):
    __tablename__ = "infrastructure_types"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text)


class GrowingSystemType(CommonColumns, Base):
    __tablename__ = "growing_system_types"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text)


class CropCategory(CommonColumns, Base):
    __tablename__ = "crop_categories"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text)


class QualityGrade(CommonColumns, Base):
    __tablename__ = "quality_grades"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text)


class SensorType(CommonColumns, Base):
    __tablename__ = "sensor_types"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(20))
    normal_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    normal_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))
