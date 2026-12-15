from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import INT_MAX, NamedRef, PageParams, RowId
from api.schemas.reference import CityResponse

Name = Annotated[
    str, Field(min_length=1, max_length=100, description="Unique farm name")
]
StreetAddress = Annotated[str, Field(min_length=1, max_length=200)]
CityId = Annotated[RowId, Field(description="Id from GET /cities")]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
InfrastructureTypeId = Annotated[
    RowId, Field(description="Id from GET /infrastructure-types")
]
GrowingSystemTypeId = Annotated[
    RowId, Field(description="Id from GET /growing-system-types")
]
FloorArea = Annotated[
    int, Field(gt=0, le=INT_MAX, description="Floor area in square metres")
]
GrowingBeds = Annotated[int, Field(gt=0, le=INT_MAX)]


class FarmCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "name": "UG Farm 001",
                    "street_address": "Gierschnerplatz 111",
                    "city_id": 1,
                    "latitude": 52.559075,
                    "longitude": 13.312068,
                    "infrastructure_type_id": 1,
                    "growing_system_type_id": 1,
                    "floor_area_sq_m": 2031,
                    "growing_beds": 640,
                }
            ]
        },
    )

    name: Name
    street_address: StreetAddress
    city_id: CityId
    latitude: Latitude
    longitude: Longitude
    infrastructure_type_id: InfrastructureTypeId
    growing_system_type_id: GrowingSystemTypeId
    floor_area_sq_m: FloorArea
    growing_beds: GrowingBeds


class FarmUpdate(BaseModel):
    # Only the fields that are sent are changed.

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"growing_beds": 700}]},
    )

    # None as the default means "not sent", explicit null is rejected
    name: Name = None
    street_address: StreetAddress = None
    city_id: CityId = None
    latitude: Latitude = None
    longitude: Longitude = None
    infrastructure_type_id: InfrastructureTypeId = None
    growing_system_type_id: GrowingSystemTypeId = None
    floor_area_sq_m: FloorArea = None
    growing_beds: GrowingBeds = None


class FarmResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "UG Farm 001",
                    "street_address": "Gierschnerplatz 111",
                    "city": {
                        "id": 1,
                        "name": "Berlin",
                        "region": "Berlin",
                        "country": "Germany",
                    },
                    "latitude": 52.559075,
                    "longitude": 13.312068,
                    "infrastructure_type": {"id": 1, "name": "Aeroponic Facility"},
                    "growing_system_type": {"id": 1, "name": "Vertical Farming"},
                    "floor_area_sq_m": 2031,
                    "growing_beds": 640,
                    "created_at": 1767225600,
                    "updated_at": 1767225600,
                }
            ]
        },
    )

    id: int
    name: str
    street_address: str
    city: CityResponse
    latitude: float
    longitude: float
    infrastructure_type: NamedRef
    growing_system_type: NamedRef
    floor_area_sq_m: int
    growing_beds: int
    created_at: int = Field(description="Seconds since the Unix epoch, UTC")
    updated_at: int = Field(description="Seconds since the Unix epoch, UTC")


class FarmListParams(PageParams):
    city_id: RowId | None = Field(None, description="Only farms in this city")
