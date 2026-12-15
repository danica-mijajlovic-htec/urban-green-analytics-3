from pydantic import ConfigDict, Field

from api.schemas.common import (
    Id,
    Int32Positive,
    Number,
    RequestSchema,
    ResponseSchema,
    UpdateSchema,
)
from api.schemas.pagination import PaginationParams
from api.schemas.reference import CityRead, IdName


class FarmLocation(ResponseSchema):
    street_address: str
    city: CityRead
    latitude: Number = Field(description="Degrees, -90 to 90.")
    longitude: Number = Field(description="Degrees, -180 to 180.")


class FarmCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "UG Farm 100",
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
        }
    )

    name: str = Field(min_length=1, max_length=100, description="Unique name.")
    street_address: str = Field(min_length=1, max_length=200)
    city_id: Id = Field(description="Id of an existing city.")
    latitude: float = Field(ge=-90, le=90, description="Up to 6 decimals.")
    longitude: float = Field(ge=-180, le=180, description="Up to 6 decimals.")
    infrastructure_type_id: Id
    growing_system_type_id: Id
    floor_area_sq_m: Int32Positive
    growing_beds: Int32Positive


class FarmUpdate(UpdateSchema):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    street_address: str | None = Field(default=None, min_length=1, max_length=200)
    city_id: Id | None = Field(default=None)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    infrastructure_type_id: Id | None = Field(default=None)
    growing_system_type_id: Id | None = Field(default=None)
    floor_area_sq_m: Int32Positive | None = Field(default=None)
    growing_beds: Int32Positive | None = Field(default=None)


class FarmRead(ResponseSchema):
    id: int
    name: str
    location: FarmLocation
    infrastructure_type: IdName
    growing_system_type: IdName
    floor_area_sq_m: int
    growing_beds: int
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class FarmFilters(PaginationParams):
    city_id: Id | None = Field(default=None, description="Only farms in this city.")
    infrastructure_type_id: Id | None = Field(default=None)
    growing_system_type_id: Id | None = Field(default=None)
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive part of the farm name.",
    )
