import time
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from api.schemas.common import PartialUpdate, RequestBody
from api.schemas.pagination import PageParams
from api.schemas.sensor import FarmSummary


def _not_in_future(value: int) -> int:
    if value > int(time.time()):
        raise ValueError("harvested_at cannot be in the future")
    return value


HarvestTime = Annotated[
    int,
    Field(
        gt=0,
        description="When the crop was harvested, in UTC epoch seconds. "
        "Set by the client, never in the future.",
        examples=[1788975000],
    ),
    AfterValidator(_not_in_future),
]

Weight = Annotated[
    Decimal,
    Field(gt=0, max_digits=10, decimal_places=2, examples=[302.6]),
]

GradeName = Annotated[
    str,
    Field(
        min_length=1,
        max_length=100,
        description="Name of an existing quality grade.",
        examples=["Grade A - Premium"],
    ),
]


class CropSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class HarvestCreate(RequestBody):
    farm_id: int = Field(gt=0, examples=[35])
    crop_id: int = Field(gt=0, examples=[3])
    quality_grade: GradeName
    weight_kg: Weight
    harvested_at: HarvestTime


class HarvestUpdate(PartialUpdate):
    model_config = ConfigDict(json_schema_extra={"examples": [{"weight_kg": 310.5}]})

    quality_grade: GradeName | None = None
    weight_kg: Weight | None = None
    harvested_at: HarvestTime | None = None


class HarvestResponse(BaseModel):
    id: int
    farm: FarmSummary
    crop: CropSummary
    quality_grade: str
    weight_kg: float
    harvested_at: int = Field(
        description="When the crop was harvested, in UTC epoch seconds."
    )
    created_at: int = Field(
        description="When the harvest was logged, in UTC epoch seconds. Set by the API."
    )
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PageParams):
    model_config = ConfigDict(extra="forbid")

    farm_id: int | None = Field(default=None, gt=0)
    crop_id: int | None = Field(default=None, gt=0)
    quality_grade: str | None = Field(default=None, min_length=1)
    harvested_from: int | None = Field(
        default=None,
        ge=0,
        description="Harvested at or after this time, UTC epoch seconds.",
    )
    harvested_to: int | None = Field(
        default=None,
        ge=0,
        description="Harvested at or before this time, UTC epoch seconds.",
    )
    sort: Literal["-harvested_at", "harvested_at", "-weight_kg", "weight_kg"] = (
        "-harvested_at"
    )

    @model_validator(mode="after")
    def range_in_order(self) -> Self:
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from must not be after harvested_to")
        return self
