from decimal import Decimal

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.reference import City, GrowingSystemType, InfrastructureType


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

    city: Mapped[City] = relationship(lazy="raise")
    infrastructure_type: Mapped[InfrastructureType] = relationship(lazy="raise")
    growing_system_type: Mapped[GrowingSystemType] = relationship(lazy="raise")
