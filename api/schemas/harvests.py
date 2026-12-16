from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field, model_validator

from api.schemas.common import (
    BIGINT_MAX,
    Id,
    Number,
    RequestSchema,
    ResponseSchema,
    UpdateSchema,
)
from api.schemas.pagination import PaginationParams
from api.schemas.reference import IdName, NamedReference

WeightKg = Annotated[
    Decimal,
    Field(gt=0, max_digits=10, decimal_places=2),
]

EpochSeconds = Annotated[
    int,
    Field(ge=0, le=BIGINT_MAX),
]

HarvestSortBy = Literal["id", "harvested_at", "created_at", "weight_kg"]
SortOrder = Literal["asc", "desc"]


class HarvestCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "farm_id": 2,
                    "crop_id": 3,
                    "quality_grade_id": 1,
                    "weight_kg": 52.56,
                    "harvested_at": 1690000000,
                }
            ]
        }
    )

    farm_id: Id = Field(description="Id of an existing farm.")
    crop_id: Id = Field(description="Id of an existing crop.")
    quality_grade_id: Id = Field(description="Id of an existing quality grade.")
    weight_kg: WeightKg = Field(description="Weight in kilograms.")
    harvested_at: EpochSeconds = Field(description="UTC epoch seconds.")


class HarvestUpdate(UpdateSchema):
    """Only the fields sent are changed."""

    farm_id: Id | None = None
    crop_id: Id | None = None
    quality_grade_id: Id | None = None
    weight_kg: WeightKg | None = None
    harvested_at: EpochSeconds | None = None


class HarvestRead(ResponseSchema):
    id: int
    farm: IdName
    crop: IdName
    quality_grade: NamedReference
    weight_kg: Number
    harvested_at: int = Field(description="UTC epoch seconds.")
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PaginationParams):
    farm_id: Id | None = Field(
        default=None,
        description="Only harvests in this farm.",
    )
    crop_id: Id | None = Field(
        default=None,
        description="Only harvests of this crop.",
    )
    quality_grade_id: Id | None = Field(
        default=None,
        description="Only harvests with this quality grade.",
    )
    harvested_from: EpochSeconds | None = Field(
        default=None,
        description="Inclusive lower harvest time in UTC epoch seconds.",
    )
    harvested_to: EpochSeconds | None = Field(
        default=None,
        description="Inclusive upper harvest time in UTC epoch seconds.",
    )

    sort_by: HarvestSortBy = "harvested_at"
    sort_order: SortOrder = "desc"

    @model_validator(mode="after")
    def validate_harvest_range(self) -> Self:
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from must not be after harvested_to.")

        return self
