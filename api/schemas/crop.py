from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

REQUEST_CONFIG = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CropCreate(BaseModel):
    model_config = REQUEST_CONFIG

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


class CropUpdate(BaseModel):
    model_config = REQUEST_CONFIG

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="New unique name of the crop.",
        examples=["Wild Arugula"],
    )
    category: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Name of an existing crop category.",
        examples=["Herbs"],
    )
    description: str | None = Field(
        default=None,
        min_length=1,
        description="What the crop is.",
        examples=["Spicy salad green"],
    )

    @model_validator(mode="after")
    def reject_null(self) -> Self:
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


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
