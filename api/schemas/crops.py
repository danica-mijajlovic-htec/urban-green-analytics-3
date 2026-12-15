from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from api.models import Crop
from api.schemas.common import Name, PatchModel, Timestamp
from api.schemas.reference import ReferenceOut


class CropCreate(BaseModel):
    """Everything needed to create a crop."""

    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["Basil"])
    crop_category_id: int = Field(gt=0, examples=[1])
    description: str = Field(min_length=1, examples=["Sweet basil."])


class CropUpdate(PatchModel):
    """Only the fields that should change. Leave out the rest."""

    name: Name | None = None
    crop_category_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, min_length=1)


class CropOut(BaseModel):
    id: int = Field(examples=[3])
    name: str = Field(examples=["Basil"])
    crop_category: ReferenceOut
    description: str = Field(examples=["Sweet basil."])
    created_at: Timestamp
    updated_at: Timestamp

    @classmethod
    def from_model(cls, crop: Crop) -> Self:
        """Build the API shape from the database row."""
        return cls(
            id=crop.id,
            name=crop.name,
            crop_category=ReferenceOut.model_validate(crop.crop_category),
            description=crop.description,
            created_at=crop.created_at,
            updated_at=crop.updated_at,
        )


@dataclass(frozen=True)
class CropFilters:
    """Filters a client can apply to the list of crops."""

    name: str | None = None
    crop_category_id: int | None = None
