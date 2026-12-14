from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import PartialUpdate, RequestBody


class FarmSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class SensorCreate(RequestBody):
    farm_id: int = Field(
        gt=0,
        description="Id of the farm the sensor is installed in. "
        "It cannot be changed later.",
        examples=[1],
    )
    sensor_type: str = Field(
        min_length=1,
        max_length=100,
        description="Name of an existing sensor type.",
        examples=["Temperature"],
    )
    serial_number: str = Field(
        min_length=1,
        max_length=50,
        description="Unique serial number of the device.",
        examples=["UG-001-1-4E80F1"],
    )


class SensorUpdate(PartialUpdate):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"sensor_type": "Humidity"}]}
    )

    sensor_type: str | None = Field(default=None, min_length=1, max_length=100)
    serial_number: str | None = Field(default=None, min_length=1, max_length=50)


class SensorResponse(BaseModel):
    id: int
    serial_number: str
    sensor_type: str
    farm: FarmSummary
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")
