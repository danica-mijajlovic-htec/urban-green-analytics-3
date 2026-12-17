from decimal import Decimal
from typing import Annotated, Literal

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
from api.schemas.reference import IdName

HarvestSort = Literal[
    "harvested_at",
    "-harvested_at",
    "weight_kg",
    "-weight_kg",
    "created_at",
    "-created_at",
]

EpochSeconds = Annotated[
    int, Field(ge=0, le=BIGINT_MAX, description="UTC epoch seconds.")
]

WeightKg = Annotated[
    Decimal,
    Field(gt=0, max_digits=10, decimal_places=2, description="Kilograms."),
]


class HarvestReference(IdName):
    deleted: bool = Field(
        validation_alias="is_deleted",
        description="True if it has been deleted since the harvest was logged.",
    )


class HarvestCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "farm_id": 1,
                    "crop_id": 1,
                    "quality_grade_id": 1,
                    "weight_kg": 302.6,
                    "harvested_at": 1765713600,
                }
            ]
        }
    )

    farm_id: Id
    crop_id: Id
    quality_grade_id: Id
    weight_kg: WeightKg
    harvested_at: EpochSeconds = Field(
        description="When the crop was harvested. Can't be in the future."
    )


class HarvestUpdate(UpdateSchema):
    """Only the fields sent are changed."""

    farm_id: Id | None = Field(default=None)
    crop_id: Id | None = Field(default=None)
    quality_grade_id: Id | None = Field(default=None)
    weight_kg: WeightKg | None = Field(default=None)
    harvested_at: EpochSeconds | None = Field(default=None)


class HarvestRead(ResponseSchema):
    id: int
    farm: HarvestReference
    crop: HarvestReference
    quality_grade: HarvestReference
    weight_kg: Number = Field(description="Kilograms.")
    harvested_at: int = Field(description="When harvested, UTC epoch seconds.")
    created_at: int = Field(description="When logged, UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PaginationParams):
    farm_id: Id | None = Field(default=None)
    crop_id: Id | None = Field(default=None)
    quality_grade_id: Id | None = Field(default=None)
    harvested_from: EpochSeconds | None = Field(
        default=None, description="Harvested at or after this time"
    )
    harvested_to: EpochSeconds | None = Field(
        default=None, description="Harvested at or before this time"
    )
    sort: HarvestSort = Field(
        default="-harvested_at",
        description="Field to sort by. A leading '-' sorts newest or largest first.",
    )

    @model_validator(mode="after")
    def check_time_range(self):
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from must not be after harvested_to")
        return self
