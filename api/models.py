from decimal import Decimal
from typing import Annotated

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

BigInt = Annotated[int, mapped_column(BigInteger)]


class Base(DeclarativeBase):
    pass


class SoftDeleteMixin:
    """Marks a table whose rows are hidden when deleted."""

    is_deleted: Mapped[bool] = mapped_column(server_default=text("false"))


class Entity(SoftDeleteMixin, Base):
    """Columns every table in the schema has."""

    __abstract__ = True

    id: Mapped[BigInt] = mapped_column(Identity(always=True), primary_key=True)
    created_at: Mapped[BigInt]
    updated_at: Mapped[BigInt]


class City(Entity):
    __tablename__ = "cities"

    name: Mapped[str] = mapped_column(String(100))
    region: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))


class InfrastructureType(Entity):
    __tablename__ = "infrastructure_types"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)


class GrowingSystemType(Entity):
    __tablename__ = "growing_system_types"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)


class CropCategory(Entity):
    __tablename__ = "crop_categories"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)


class SensorType(Entity):
    __tablename__ = "sensor_types"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(20))
    normal_min: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    normal_max: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class Farm(Entity):
    __tablename__ = "farms"

    name: Mapped[str] = mapped_column(String(100))
    street_address: Mapped[str] = mapped_column(String(200))
    city_id: Mapped[BigInt] = mapped_column(ForeignKey("cities.id"))
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    infrastructure_type_id: Mapped[BigInt] = mapped_column(
        ForeignKey("infrastructure_types.id")
    )
    growing_system_type_id: Mapped[BigInt] = mapped_column(
        ForeignKey("growing_system_types.id")
    )
    floor_area_sq_m: Mapped[int]
    growing_beds: Mapped[int]

    city: Mapped[City] = relationship(lazy="raise")
    infrastructure_type: Mapped[InfrastructureType] = relationship(lazy="raise")
    growing_system_type: Mapped[GrowingSystemType] = relationship(lazy="raise")


class Crop(Entity):
    __tablename__ = "crops"

    name: Mapped[str] = mapped_column(String(100))
    crop_category_id: Mapped[BigInt] = mapped_column(ForeignKey("crop_categories.id"))
    description: Mapped[str] = mapped_column(Text)

    crop_category: Mapped[CropCategory] = relationship(lazy="raise")


class Sensor(Entity):
    __tablename__ = "sensors"

    farm_id: Mapped[BigInt] = mapped_column(ForeignKey("farms.id"))
    sensor_type_id: Mapped[BigInt] = mapped_column(ForeignKey("sensor_types.id"))
    serial_number: Mapped[str] = mapped_column(String(50))

    sensor_type: Mapped[SensorType] = relationship(lazy="raise")


class QualityGrade(Entity):
    __tablename__ = "quality_grades"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)


class Harvest(Entity):
    __tablename__ = "harvests"

    farm_id: Mapped[BigInt] = mapped_column(ForeignKey("farms.id"))
    crop_id: Mapped[BigInt] = mapped_column(ForeignKey("crops.id"))
    quality_grade_id: Mapped[BigInt] = mapped_column(ForeignKey("quality_grades.id"))
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    harvested_at: Mapped[BigInt]

    farm: Mapped[Farm] = relationship(lazy="raise")
    crop: Mapped[Crop] = relationship(lazy="raise")
    quality_grade: Mapped[QualityGrade] = relationship(lazy="raise")


class Role(Entity):
    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)


class User(Entity):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "email = lower(trim(email))",
            name="ck_users_email_normalized",
        ),
    )

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(255))


class UserPermission(Entity):
    __tablename__ = "user_permissions"

    user_id: Mapped[BigInt] = mapped_column(ForeignKey("users.id"))
    farm_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("farms.id"))
    role_id: Mapped[BigInt] = mapped_column(ForeignKey("roles.id"))

    role: Mapped[Role] = relationship(lazy="raise")
