from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from api.schemas.common import (
    EpochSeconds,
    Id,
    Number,
    RequestSchema,
    ResponseSchema,
    UpdateSchema,
)
from api.schemas.pagination import PaginationParams

MAX_WEIGHT_KG = 99_999_999.99


def _two_decimals(value: float | None) -> float | None:
    if value is not None and round(value, 2) != value:
        raise ValueError("At most 2 decimal places.")
    return value


class CropRef(ResponseSchema):
    id: int
    name: str = Field(examples=["Genovese Basil"])


class QualityGradeRef(ResponseSchema):
    id: int
    name: str = Field(examples=["A"])


class HarvestCreate(RequestSchema):
    """Timestamps are set by the API, not accepted in requests."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "farm_id": 1,
                    "crop_id": 1,
                    "quality_grade_id": 1,
                    "weight_kg": 12.5,
                    "harvested_at": 1760000000,
                }
            ]
        }
    )

    farm_id: Id = Field(description="Farm the crop was harvested on. Fixed.")
    crop_id: Id = Field(description="Crop that was harvested. Fixed.")
    quality_grade_id: Id = Field(description="Id of an existing quality grade.")
    weight_kg: float = Field(
        gt=0,
        le=MAX_WEIGHT_KG,
        allow_inf_nan=False,
        description="Harvested weight in kg, at most 2 decimals.",
    )
    harvested_at: EpochSeconds = Field(
        description="When the crop was harvested, UTC epoch seconds. "
        "Cannot be in the future."
    )

    _check_weight = field_validator("weight_kg")(_two_decimals)


class HarvestUpdate(UpdateSchema):
    """`farm_id` and `crop_id` cannot be changed, so not accepted."""

    quality_grade_id: Id | None = Field(default=None)
    weight_kg: float | None = Field(
        default=None, gt=0, le=MAX_WEIGHT_KG, allow_inf_nan=False
    )
    harvested_at: EpochSeconds | None = Field(
        default=None,
        description="UTC epoch seconds. Cannot be later than `created_at`.",
    )

    _check_weight = field_validator("weight_kg")(_two_decimals)


class HarvestRead(ResponseSchema):
    id: int
    farm_id: int
    crop: CropRef
    quality_grade: QualityGradeRef
    weight_kg: Number
    harvested_at: int = Field(
        description="When the crop was harvested, UTC epoch seconds. Set by the client."
    )
    created_at: int = Field(
        description="When the harvest was logged, UTC epoch seconds. Set by the API."
    )
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PaginationParams):
    farm_id: Id | None = Field(default=None, description="Only this farm.")
    crop_id: Id | None = Field(default=None, description="Only this crop.")
    quality_grade_id: Id | None = Field(default=None, description="Only this grade.")
    harvested_from: EpochSeconds | None = Field(
        default=None, description="Harvested at or after this time (epoch seconds)."
    )
    harvested_to: EpochSeconds | None = Field(
        default=None, description="Harvested at or before this time (epoch seconds)."
    )
    sort_by: Literal["harvested_at", "created_at", "weight_kg"] = Field(
        default="harvested_at"
    )
    order: Literal["asc", "desc"] = Field(
        default="desc", description="Ties are broken by id in the same direction."
    )

    @model_validator(mode="after")
    def check_range(self):
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from cannot be later than harvested_to.")
        return self
