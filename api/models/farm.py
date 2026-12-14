from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.reference import City, GrowingSystemType, InfrastructureType


class Farm(CommonColumns, Base):
    __tablename__ = "farms"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    street_address: Mapped[str] = mapped_column(String(200))
    city_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("cities.id"))
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    infrastructure_type_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("infrastructure_types.id")
    )
    growing_system_type_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("growing_system_types.id")
    )
    floor_area_sq_m: Mapped[int] = mapped_column(Integer)
    growing_beds: Mapped[int] = mapped_column(Integer)

    city: Mapped[City] = relationship()
    infrastructure_type: Mapped[InfrastructureType] = relationship()
    growing_system_type: Mapped[GrowingSystemType] = relationship()
