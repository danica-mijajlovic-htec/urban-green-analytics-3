from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.common import PaginationParams
from api.schemas.reference import (
    CityResponse,
    GrowingSystemTypeResponse,
    InfrastructureTypeResponse,
)

ResourceId = Annotated[int, Field(gt=0, le=9223372036854775807)]
PositiveInt = Annotated[int, Field(gt=0, le=2147483647)]
FarmName = Annotated[str, Field(min_length=1, max_length=100)]
StreetAddress = Annotated[str, Field(min_length=1, max_length=200)]

Latitude = Annotated[
    Decimal,
    Field(ge=-90, le=90, max_digits=9, decimal_places=6),
]

Longitude = Annotated[
    Decimal,
    Field(ge=-180, le=180, max_digits=9, decimal_places=6),
]


class FarmCreate(BaseModel):
    """Data required to create a farm."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: FarmName = Field(examples=["Urban Green Farm"])
    street_address: StreetAddress = Field(examples=["Main Street 15"])
    city_id: ResourceId
    latitude: Latitude
    longitude: Longitude
    infrastructure_type_id: ResourceId
    growing_system_type_id: ResourceId
    floor_area_sq_m: PositiveInt
    growing_beds: PositiveInt


class FarmPatch(BaseModel):
    """Fields that can be updated on an existing farm."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: FarmName | None = None
    street_address: StreetAddress | None = None
    city_id: ResourceId | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    infrastructure_type_id: ResourceId | None = None
    growing_system_type_id: ResourceId | None = None
    floor_area_sq_m: PositiveInt | None = None
    growing_beds: PositiveInt | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")

        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")

        return self


class FarmResponse(FarmCreate):
    """Farm returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: ResourceId
    created_at: int
    updated_at: int

    city: CityResponse | None
    infrastructure_type: InfrastructureTypeResponse | None
    growing_system_type: GrowingSystemTypeResponse | None


class FarmFilters(PaginationParams):
    """Pagination and optional farm search filters."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: FarmName | None = None
    city_id: ResourceId | None = None
    infrastructure_type_id: ResourceId | None = None
    growing_system_type_id: ResourceId | None = None
