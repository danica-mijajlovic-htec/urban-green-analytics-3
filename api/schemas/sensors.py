from dataclasses import dataclass
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api.models import Sensor
from api.schemas.common import PatchModel, Timestamp
from api.schemas.reference import ReferenceOut

SerialNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
]


class SensorCreate(BaseModel):
    """Everything needed to register a sensor on a farm."""

    model_config = ConfigDict(extra="forbid")

    farm_id: int = Field(gt=0, examples=[1])
    sensor_type_id: int = Field(gt=0, examples=[1])
    serial_number: SerialNumber = Field(examples=["UG-001-1-4E80F1"])


class SensorUpdate(PatchModel):
    """Only the fields that should change.

    The farm cannot be changed: a sensor stays on the farm it was
    installed in.
    """

    sensor_type_id: int | None = Field(default=None, gt=0)
    serial_number: SerialNumber | None = None


class SensorTypeSummary(ReferenceOut):
    unit: str = Field(examples=["°C"])


class SensorOut(BaseModel):
    id: int = Field(examples=[12])
    serial_number: str = Field(examples=["UG-001-1-4E80F1"])
    farm: ReferenceOut
    sensor_type: SensorTypeSummary
    created_at: Timestamp
    updated_at: Timestamp

    @classmethod
    def from_model(cls, sensor: Sensor) -> Self:
        """Build the API shape from the database row."""
        return cls(
            id=sensor.id,
            serial_number=sensor.serial_number,
            farm=ReferenceOut.model_validate(sensor.farm),
            sensor_type=SensorTypeSummary.model_validate(sensor.sensor_type),
            created_at=sensor.created_at,
            updated_at=sensor.updated_at,
        )


@dataclass(frozen=True)
class SensorFilters:
    """Filters a client can apply to the list of sensors."""

    farm_id: int | None = None
    sensor_type_id: int | None = None
    serial_number: str | None = None
