from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.common import PaginationParams
from api.schemas.farms import ResourceId
from api.schemas.reference import CropCategoryResponse

CropName = Annotated[str, Field(min_length=1, max_length=100)]
CropDescription = Annotated[str, Field(min_length=1)]


class CropCreate(BaseModel):
    """Data required to create a crop."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: CropName = Field(examples=["Basil"])
    crop_category_id: ResourceId
    description: CropDescription = Field(examples=["Aromatic herb used in cooking."])


class CropPatch(BaseModel):
    """Fields that can be updated on a crop."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: CropName | None = None
    crop_category_id: ResourceId | None = None
    description: CropDescription | None = None

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")

        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null.")

        return self


class CropResponse(CropCreate):
    """Crop returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: ResourceId
    created_at: int
    updated_at: int
    crop_category: CropCategoryResponse | None


class CropFilters(PaginationParams):
    """Pagination and optional crop filters."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: CropName | None = None
    crop_category_id: ResourceId | None = None
