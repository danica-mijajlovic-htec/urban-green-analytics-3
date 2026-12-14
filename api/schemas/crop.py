from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import PartialUpdate, RequestBody


class CropCreate(RequestBody):
    name: str = Field(
        min_length=1,
        max_length=100,
        description="Unique name of the crop.",
        examples=["Arugula"],
    )
    category: str = Field(
        min_length=1,
        max_length=100,
        description="Name of an existing crop category.",
        examples=["Leafy Greens"],
    )
    description: str = Field(
        min_length=1,
        description="What the crop is.",
        examples=["Peppery salad green"],
    )


class CropUpdate(PartialUpdate):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"description": "Spicy salad green"}]}
    )

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="New unique name of the crop.",
    )
    category: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Name of an existing crop category.",
    )
    description: str | None = Field(
        default=None,
        min_length=1,
        description="What the crop is.",
    )


class CropResponse(BaseModel):
    id: int
    name: str = Field(examples=["Arugula"])
    category: str = Field(examples=["Leafy Greens"])
    description: str = Field(examples=["Peppery salad green"])
    created_at: int = Field(
        description="When the crop was created, in UTC epoch seconds."
    )
    updated_at: int = Field(
        description="When the crop last changed, in UTC epoch seconds."
    )
