from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.models import Farm
from api.schemas.common import Name, Timestamp
from api.schemas.reference import CityOut, ReferenceOut


class LocationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    street_address: str = Field(min_length=1, max_length=200, examples=["Torstrasse 1"])
    city_id: int = Field(gt=0, examples=[4])
    latitude: float = Field(ge=-90, le=90, examples=[52.52])
    longitude: float = Field(ge=-180, le=180, examples=[13.405])


class FarmCreate(BaseModel):
    """Everything needed to create a farm"""

    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["UG Farm 101"])
    location: LocationIn
    infrastructure_type_id: int = Field(gt=0, examples=[2])
    growing_system_type_id: int = Field(gt=0, examples=[1])
    floor_area_sq_m: int = Field(gt=0, examples=[450])
    growing_beds: int = Field(gt=0, examples=[30])


class PatchModel(BaseModel):
    """Base for PATCH bodies: unknown fields and nulls are rejected"""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _reject_nulls(self):
        nulls = sorted(
            name for name in self.model_fields_set if getattr(self, name) is None
        )
        if nulls:
            raise ValueError(f"Fields cannot be null: {', '.join(nulls)}")
        return self


class LocationUpdate(PatchModel):
    street_address: str | None = Field(default=None, min_length=1, max_length=200)
    city_id: int | None = Field(default=None, gt=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class FarmUpdate(PatchModel):
    name: Name | None = None
    location: LocationUpdate | None = None
    infrastructure_type_id: int | None = Field(default=None, gt=0)
    growing_system_type_id: int | None = Field(default=None, gt=0)
    floor_area_sq_m: int | None = Field(default=None, gt=0)
    growing_beds: int | None = Field(default=None, gt=0)


class LocationOut(BaseModel):
    street_address: str = Field(examples=["Torstrasse 1"])
    city: CityOut
    latitude: float = Field(ge=-90, le=90, examples=[52.52])
    longitude: float = Field(ge=-180, le=180, examples=[13.405])


class FarmOut(BaseModel):
    id: int = Field(examples=[7])
    name: str = Field(examples=["UG Farm 101"])
    location: LocationOut
    infrastructure_type: ReferenceOut
    growing_system_type: ReferenceOut
    floor_area_sq_m: int = Field(examples=[450])
    growing_beds: int = Field(examples=[30])
    created_at: Timestamp
    updated_at: Timestamp

    @classmethod
    def from_model(cls, farm: Farm):
        return cls(
            id=farm.id,
            name=farm.name,
            location=LocationOut(
                street_address=farm.street_address,
                city=CityOut.model_validate(farm.city),
                latitude=farm.latitude,
                longitude=farm.longitude,
            ),
            infrastructure_type=ReferenceOut.model_validate(farm.infrastructure_type),
            growing_system_type=ReferenceOut.model_validate(farm.growing_system_type),
            floor_area_sq_m=farm.floor_area_sq_m,
            growing_beds=farm.growing_beds,
            created_at=farm.created_at,
            updated_at=farm.updated_at,
        )


@dataclass(frozen=True)
class FarmFilters:
    """Filters a client can apply to the list of farms."""

    name: str | None = None
    city_id: int | None = None
    infrastructure_type_id: int | None = None
    growing_system_type_id: int | None = None
