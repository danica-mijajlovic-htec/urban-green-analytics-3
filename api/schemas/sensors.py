from pydantic import ConfigDict, Field

from api.schemas.common import Id, RequestSchema, ResponseSchema, UpdateSchema
from api.schemas.pagination import PaginationParams


class SensorTypeRef(ResponseSchema):
    id: int
    name: str = Field(examples=["Temperature"])
    unit: str = Field(examples=["°C"])


class SensorCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"farm_id": 1, "sensor_type_id": 1, "serial_number": "TEMP-0001"}
            ]
        }
    )

    farm_id: Id = Field(
        description="Farm the sensor is installed in. Cannot be changed later."
    )
    sensor_type_id: Id = Field(description="Id of an existing sensor type.")
    serial_number: str = Field(
        min_length=1, max_length=50, description="Unique serial number."
    )


class SensorUpdate(UpdateSchema):
    """The farm cannot be changed, so `farm_id` is not accepted here."""

    sensor_type_id: Id | None = Field(default=None)
    serial_number: str | None = Field(default=None, min_length=1, max_length=50)


class SensorRead(ResponseSchema):
    id: int
    serial_number: str
    farm_id: int
    sensor_type: SensorTypeRef
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class SensorFilters(PaginationParams):
    farm_id: Id | None = Field(default=None, description="Only sensors of this farm.")
    sensor_type_id: Id | None = Field(
        default=None, description="Only sensors of this type."
    )
