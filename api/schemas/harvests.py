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

EpochSeconds = Annotated[int, Field(ge=0, le=BIGINT_MAX)]
Weight = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class FarmRef(ResponseSchema):
    id: int
    name: str = Field(examples=["UG Farm 035"])
    is_deleted: bool = Field(
        default=False, description="True if the farm was deleted later."
    )


class CropRef(ResponseSchema):
    id: int
    name: str = Field(examples=["Basil"])
    is_deleted: bool = Field(
        default=False, description="True if the crop was deleted later."
    )


class QualityGradeRef(ResponseSchema):
    id: int
    name: str = Field(examples=["Grade A - Premium"])
    is_deleted: bool = Field(
        default=False, description="True if the grade was deleted later."
    )


class HarvestCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "farm_id": 35,
                    "crop_id": 3,
                    "quality_grade_id": 1,
                    "weight_kg": 302.6,
                    "harvested_at": 1788975000,
                }
            ]
        }
    )

    farm_id: Id = Field(description="Id of an existing farm. It never changes.")
    crop_id: Id = Field(description="Id of an existing crop. It never changes.")
    quality_grade_id: Id = Field(description="Id of an existing quality grade.")
    weight_kg: Weight
    harvested_at: EpochSeconds = Field(
        description="When the crop was harvested, in UTC epoch seconds. "
        "Set by the client, never in the future."
    )


class HarvestUpdate(UpdateSchema):
    """Only the fields sent are changed. Farm and crop never change."""

    quality_grade_id: Id | None = Field(default=None)
    weight_kg: Weight | None = Field(default=None)
    harvested_at: EpochSeconds | None = Field(default=None)


class HarvestRead(ResponseSchema):
    id: int
    farm: FarmRef
    crop: CropRef
    quality_grade: QualityGradeRef
    weight_kg: Number
    harvested_at: int = Field(
        description="When the crop was harvested, in UTC epoch seconds."
    )
    created_at: int = Field(
        description="When the harvest was logged, in UTC epoch seconds. Set by the API."
    )
    updated_at: int = Field(description="UTC epoch seconds.")


class HarvestFilters(PaginationParams):
    farm_id: Id | None = Field(default=None, description="Only this farm.")
    crop_id: Id | None = Field(default=None, description="Only this crop.")
    quality_grade_id: Id | None = Field(
        default=None, description="Only this quality grade."
    )
    harvested_from: EpochSeconds | None = Field(
        default=None,
        description="Harvested at or after this time, UTC epoch seconds.",
    )
    harvested_to: EpochSeconds | None = Field(
        default=None,
        description="Harvested at or before this time, UTC epoch seconds.",
    )
    sort: Literal["-harvested_at", "harvested_at", "-weight_kg", "weight_kg"] = Field(
        default="-harvested_at",
        description="Sort key; a leading - sorts descending.",
    )

    @model_validator(mode="after")
    def range_in_order(self) -> Self:
        if (
            self.harvested_from is not None
            and self.harvested_to is not None
            and self.harvested_from > self.harvested_to
        ):
            raise ValueError("harvested_from must not be after harvested_to.")
        return self
