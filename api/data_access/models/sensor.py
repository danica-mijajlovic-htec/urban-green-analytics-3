from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.data_access.models.base import BaseModel
from api.data_access.models.farm import Farm
from api.data_access.models.reference import SensorType


class Sensor(BaseModel):
    """Sensor installed on a farm."""

    __tablename__ = "sensors"

    farm_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("farms.id"),
        nullable=False,
    )

    sensor_type_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sensor_types.id"),
        nullable=False,
    )

    serial_number: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True,
    )

    farm: Mapped[Farm] = relationship(lazy="raise")

    sensor_type: Mapped[SensorType] = relationship(
        lazy="raise",
    )
