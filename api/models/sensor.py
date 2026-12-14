from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.farm import Farm
from api.models.reference import SensorType


class Sensor(CommonColumns, Base):
    __tablename__ = "sensors"

    farm_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("farms.id"))
    sensor_type_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sensor_types.id")
    )
    serial_number: Mapped[str] = mapped_column(String(50), unique=True)

    farm: Mapped[Farm] = relationship()
    sensor_type: Mapped[SensorType] = relationship()
