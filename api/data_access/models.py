import time
from decimal import Decimal

from sqlalchemy import ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now_epoch() -> int:
    return int(time.time())


class Base(DeclarativeBase):
    """Parent of every model."""


class CommonColumns:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[int] = mapped_column(default=now_epoch)
    updated_at: Mapped[int] = mapped_column(default=now_epoch)
    is_deleted: Mapped[bool] = mapped_column(default=False)


class SensorType(CommonColumns, Base):
    __tablename__ = "sensor_types"

    name: Mapped[str]
    description: Mapped[str]
    unit: Mapped[str]
    normal_min: Mapped[Decimal]
    normal_max: Mapped[Decimal]


class InfrastructureType(CommonColumns, Base):
    __tablename__ = "infrastructure_types"

    name: Mapped[str]
    description: Mapped[str]


class GrowingSystemType(CommonColumns, Base):
    __tablename__ = "growing_system_types"

    name: Mapped[str]
    description: Mapped[str]


class CropCategory(CommonColumns, Base):
    __tablename__ = "crop_categories"

    name: Mapped[str]
    description: Mapped[str]


class City(CommonColumns, Base):
    __tablename__ = "cities"

    name: Mapped[str]
    region: Mapped[str]
    country: Mapped[str]


class Farm(CommonColumns, Base):
    __tablename__ = "farms"

    name: Mapped[str]
    street_address: Mapped[str]
    city_id: Mapped[int] = mapped_column(ForeignKey("cities.id"))
    latitude: Mapped[Decimal]
    longitude: Mapped[Decimal]
    infrastructure_type_id: Mapped[int] = mapped_column(
        ForeignKey("infrastructure_types.id")
    )
    growing_system_type_id: Mapped[int] = mapped_column(
        ForeignKey("growing_system_types.id")
    )
    floor_area_sq_m: Mapped[int]
    growing_beds: Mapped[int]

    city: Mapped[City] = relationship()
    infrastructure_type: Mapped[InfrastructureType] = relationship()
    growing_system_type: Mapped[GrowingSystemType] = relationship()


class Crop(CommonColumns, Base):
    __tablename__ = "crops"

    name: Mapped[str]
    crop_category_id: Mapped[int] = mapped_column(ForeignKey("crop_categories.id"))
    description: Mapped[str]

    category: Mapped[CropCategory] = relationship()


class Sensor(CommonColumns, Base):
    __tablename__ = "sensors"

    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"))
    sensor_type_id: Mapped[int] = mapped_column(ForeignKey("sensor_types.id"))
    serial_number: Mapped[str]

    farm: Mapped[Farm] = relationship()
    sensor_type: Mapped[SensorType] = relationship()


class QualityGrade(CommonColumns, Base):
    __tablename__ = "quality_grades"

    name: Mapped[str]
    description: Mapped[str]


class Harvest(CommonColumns, Base):
    __tablename__ = "harvests"

    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"))
    crop_id: Mapped[int] = mapped_column(ForeignKey("crops.id"))
    quality_grade_id: Mapped[int] = mapped_column(ForeignKey("quality_grades.id"))
    weight_kg: Mapped[Decimal]
    harvested_at: Mapped[int]

    farm: Mapped[Farm] = relationship()
    crop: Mapped[Crop] = relationship()
    quality_grade: Mapped[QualityGrade] = relationship()
