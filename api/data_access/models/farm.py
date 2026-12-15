from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.data_access.models.base import BaseModel
from api.data_access.models.reference import (
    City,
    GrowingSystemType,
    InfrastructureType,
)


class Farm(BaseModel):
    """Farm managed by Urban Green."""

    __tablename__ = "farms"

    __table_args__ = (
        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="farms_latitude_check",
        ),
        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="farms_longitude_check",
        ),
        CheckConstraint(
            "floor_area_sq_m > 0",
            name="farms_floor_area_check",
        ),
        CheckConstraint(
            "growing_beds > 0",
            name="farms_growing_beds_check",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    street_address: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    city_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("cities.id"),
        nullable=False,
    )

    latitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6),
        nullable=False,
    )

    longitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6),
        nullable=False,
    )

    infrastructure_type_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("infrastructure_types.id"),
        nullable=False,
    )

    growing_system_type_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("growing_system_types.id"),
        nullable=False,
    )

    floor_area_sq_m: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    growing_beds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    city: Mapped[City] = relationship(lazy="raise")

    infrastructure_type: Mapped[InfrastructureType] = relationship(
        lazy="raise",
    )

    growing_system_type: Mapped[GrowingSystemType] = relationship(
        lazy="raise",
    )
