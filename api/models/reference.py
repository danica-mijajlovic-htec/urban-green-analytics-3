from decimal import Decimal

from sqlalchemy.orm import Mapped

from api.models.base import Base, CommonColumns


class City(CommonColumns, Base):
    __tablename__ = "cities"

    name: Mapped[str]
    region: Mapped[str]
    country: Mapped[str]


class InfrastructureType(CommonColumns, Base):
    __tablename__ = "infrastructure_types"

    name: Mapped[str]
    description: Mapped[str]


class GrowingSystemType(CommonColumns, Base):
    __tablename__ = "growing_system_types"

    name: Mapped[str]
    description: Mapped[str]


class SensorType(CommonColumns, Base):
    __tablename__ = "sensor_types"

    name: Mapped[str]
    description: Mapped[str]
    unit: Mapped[str]
    normal_min: Mapped[Decimal]
    normal_max: Mapped[Decimal]


class CropCategory(CommonColumns, Base):
    __tablename__ = "crop_categories"

    name: Mapped[str]
    description: Mapped[str]
