from decimal import Decimal
from enum import StrEnum
from typing import Annotated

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

EpochSeconds = Annotated[int, Field(ge=0, le=BIGINT_MAX)]

# numeric(10, 2) holds at most 99999999.99
Weight = Annotated[
    Decimal,
    Field(gt=0, lt=Decimal("100000000"), decimal_places=2, description="Kilograms."),
]


class HarvestSort(StrEnum):
    HARVESTED_AT = "harvested_at"
    HARVESTED_AT_DESC = "-harvested_at"
    WEIGHT = "weight_kg"
    WEIGHT_DESC = "-weight_kg"


class HarvestCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "farm_id": 1,
                    "crop_id": 1,
                    "quality_grade_id": 1,
                    "weight_kg": 302.6,
                    "harvested_at": 1700000000,
                }
            ]
        }
    )

    farm_id: Id = Field(description="Id of an existing farm.")
    crop_id: Id = Field(description="Id of an existing crop.")
    quality_grade_id: Id = Field(description="Id of an existing quality grade.")
    weight_kg: Weight
    harvested_at: EpochSeconds = Field(
        description=(
            "When the crop was picked, in UTC epoch seconds. Cannot be in the future."
        )
    )


class HarvestUpdate(UpdateSchema):
    """Only the fields sent are changed. The farm cannot be changed."""

    crop_id: Id | None = Field(default=None)
    quality_grade_id: Id | None = Field(default=None)
    weight_kg: Weight | None = Field(default=None)
    harvested_at: EpochSeconds | None = Field(
        default=None,
        description="When the crop was picked. Cannot be after `created_at`.",
    )


class HarvestRead(ResponseSchema):
    id: int
    farm_id: int
    crop_id: int
    quality_grade_id: int
    weight_kg: Number
    harvested_at: int = Field(
        description="When the crop was picked, in UTC epoch seconds. Set by the client."
    )
    created_at: int = Field(
        description=(
            "When the entry was logged, in UTC epoch seconds. Set by the API "
            "(up to days after `harvested_at`)."
        )
    )
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PaginationParams):
    farm_id: Id | None = Field(default=None, description="Only this farm's harvests.")
    crop_id: Id | None = Field(default=None)
    quality_grade_id: Id | None = Field(default=None)
    harvested_from: EpochSeconds | None = Field(
        default=None, description="Harvested at or after this time (inclusive)."
    )
    harvested_to: EpochSeconds | None = Field(
        default=None, description="Harvested at or before this time (inclusive)."
    )
    sort: HarvestSort = Field(
        default=HarvestSort.HARVESTED_AT_DESC,
        description="Prefix `-` sorts descending. Ties are broken by id.",
    )

    @model_validator(mode="after")
    def check_time_range(self):
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from must not be after harvested_to.")
        return self
