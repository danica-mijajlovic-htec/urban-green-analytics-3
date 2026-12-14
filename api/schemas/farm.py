"""Request and response bodies for farms."""

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import PartialUpdate, RequestBody
from api.schemas.reference import CityResponse


class FarmCreate(RequestBody):
    name: str = Field(
        min_length=1,
        max_length=100,
        description="Unique name of the farm.",
        examples=["UG Farm 001"],
    )
    street_address: str = Field(
        min_length=1, max_length=200, examples=["Hauptstrasse 1"]
    )
    city_id: int = Field(
        gt=0, description="Id of an existing city, see GET /cities.", examples=[1]
    )
    latitude: float = Field(ge=-90, le=90, examples=[52.52])
    longitude: float = Field(ge=-180, le=180, examples=[13.405])
    infrastructure_type: str = Field(
        min_length=1,
        max_length=100,
        description="Name of an existing infrastructure type.",
        examples=["Aeroponic Facility"],
    )
    growing_system_type: str = Field(
        min_length=1,
        max_length=100,
        description="Name of an existing growing system type.",
        examples=["Vertical Farming"],
    )
    floor_area_sq_m: int = Field(gt=0, examples=[1200])
    growing_beds: int = Field(gt=0, examples=[640])


class FarmUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"examples": [{"growing_beds": 700}]})

    name: str | None = Field(default=None, min_length=1, max_length=100)
    street_address: str | None = Field(default=None, min_length=1, max_length=200)
    city_id: int | None = Field(default=None, gt=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    infrastructure_type: str | None = Field(default=None, min_length=1, max_length=100)
    growing_system_type: str | None = Field(default=None, min_length=1, max_length=100)
    floor_area_sq_m: int | None = Field(default=None, gt=0)
    growing_beds: int | None = Field(default=None, gt=0)


class FarmResponse(BaseModel):
    id: int
    name: str
    street_address: str
    city: CityResponse
    latitude: float
    longitude: float
    infrastructure_type: str
    growing_system_type: str
    floor_area_sq_m: int
    growing_beds: int
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")
