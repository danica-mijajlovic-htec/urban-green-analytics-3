from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.common import PaginationParams
from api.schemas.farms import ResourceId
from api.schemas.reference import SensorTypeResponse

SerialNumber = Annotated[str, Field(min_length=1, max_length=50)]


class SensorCreate(BaseModel):
    """Data required to install a sensor."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    farm_id: ResourceId
    sensor_type_id: ResourceId
    serial_number: SerialNumber = Field(examples=["UG-001-1-AB1234"])


class SensorPatch(BaseModel):
    """Update a sensor without changing its farm."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    sensor_type_id: ResourceId | None = None
    serial_number: SerialNumber | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")

        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")

        return self


class SensorFarmResponse(BaseModel):
    """Basic information about the sensor's farm."""

    model_config = ConfigDict(from_attributes=True)

    id: ResourceId
    name: str


class SensorResponse(SensorCreate):
    """Sensor returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: ResourceId
    created_at: int
    updated_at: int
    farm: SensorFarmResponse | None
    sensor_type: SensorTypeResponse | None


class SensorFilters(PaginationParams):
    """Pagination and optional sensor filters."""

    model_config = ConfigDict(str_strip_whitespace=True)

    farm_id: ResourceId | None = None
    sensor_type_id: ResourceId | None = None
    serial_number: SerialNumber | None = None
