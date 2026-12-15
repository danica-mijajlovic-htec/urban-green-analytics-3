from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.reference import SensorType


class Sensor(CommonColumns, Base):
    __tablename__ = "sensors"

    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"))
    sensor_type_id: Mapped[int] = mapped_column(ForeignKey("sensor_types.id"))
    serial_number: Mapped[str]

    sensor_type: Mapped[SensorType] = relationship(lazy="raise")
