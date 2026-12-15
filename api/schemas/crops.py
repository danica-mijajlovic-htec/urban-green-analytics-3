from pydantic import ConfigDict, Field

from api.schemas.common import Id, RequestSchema, ResponseSchema, UpdateSchema
from api.schemas.pagination import PaginationParams


class CropCategoryRef(ResponseSchema):
    id: int
    name: str = Field(examples=["Herbs"])


class CropCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Genovese Basil",
                    "crop_category_id": 1,
                    "description": "Sweet basil for fresh sale.",
                }
            ]
        }
    )

    name: str = Field(
        min_length=1,
        max_length=100,
        description="Unique name of the crop.",
    )
    crop_category_id: Id = Field(description="Id of an existing category.")
    description: str = Field(min_length=1, description="What the crop is.")


class CropUpdate(UpdateSchema):
    """Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    crop_category_id: Id | None = Field(default=None)
    description: str | None = Field(default=None, min_length=1)


class CropRead(ResponseSchema):
    id: int
    name: str
    description: str
    crop_category: CropCategoryRef
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class CropFilters(PaginationParams):
    category_id: Id | None = Field(
        default=None, description="Only crops of this category."
    )
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive part of the crop name.",
    )
