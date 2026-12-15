from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import PageParams, RowId
from api.schemas.reference import SensorTypeResponse

SerialNumber = Annotated[
    str, Field(min_length=1, max_length=50, description="Unique serial number")
]
FarmId = Annotated[RowId, Field(description="Id from GET /farms")]
SensorTypeId = Annotated[RowId, Field(description="Id from GET /sensor-types")]


class SensorCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {"farm_id": 1, "sensor_type_id": 1, "serial_number": "UG-001-1-4E80F1"}
            ]
        },
    )

    farm_id: FarmId
    sensor_type_id: SensorTypeId
    serial_number: SerialNumber


class SensorUpdate(BaseModel):
    # Only the sent fields are changed, the farm can't be changed.

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"serial_number": "UG-001-1-NEW001"}]},
    )

    # None as the default means "not sent", explicit null is rejected
    serial_number: SerialNumber = None
    sensor_type_id: SensorTypeId = None


class SensorResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "farm_id": 1,
                    "serial_number": "UG-001-1-4E80F1",
                    "sensor_type": {
                        "id": 1,
                        "name": "Temperature",
                        "description": "Ambient temperature measurement",
                        "unit": "°C",
                        "normal_min": 18.0,
                        "normal_max": 25.0,
                    },
                    "created_at": 1767225600,
                    "updated_at": 1767225600,
                }
            ]
        },
    )

    id: int
    farm_id: int
    serial_number: str
    sensor_type: SensorTypeResponse
    created_at: int = Field(description="Seconds since the Unix epoch, UTC")
    updated_at: int = Field(description="Seconds since the Unix epoch, UTC")


class SensorListParams(PageParams):
    farm_id: RowId | None = Field(None, description="Only sensors of this farm")
    sensor_type_id: RowId | None = Field(None, description="Only sensors of this type")
