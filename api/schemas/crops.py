from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import NamedRef, PageParams, RowId


# Validates data when creating a crop
class CropCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "name": "Basil",
                    "crop_category_id": 2,
                    "description": "Aromatic herb used in Mediterranean cuisine",
                }
            ]
        },
    )

    name: str = Field(min_length=1, max_length=100, description="Unique crop name")
    crop_category_id: RowId = Field(description="Id from GET /crop-categories")
    description: str = Field(min_length=1)


# Validates data when updating a crop.
# Only the fields that are sent are changed.
class CropUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={"examples": [{"description": "Updated description"}]},
    )

    # None as the default means "not sent", an explicit null is rejected
    name: str = Field(None, min_length=1, max_length=100)
    crop_category_id: RowId = Field(None, description="Id from GET /crop-categories")
    description: str = Field(None, min_length=1)


# Defines what the API returns
class CropResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "name": "Basil",
                    "description": "Aromatic herb used in Mediterranean cuisine",
                    "crop_category": {"id": 2, "name": "Herbs"},
                    "created_at": 1767225600,
                    "updated_at": 1767225600,
                }
            ]
        },
    )

    id: int
    name: str
    description: str
    crop_category: NamedRef
    created_at: int = Field(description="Seconds since the Unix epoch, UTC")
    updated_at: int = Field(description="Seconds since the Unix epoch, UTC")


# Validates filters when listing crops
class CropListParams(PageParams):
    crop_category_id: RowId | None = Field(
        None, description="Only crops of this category"
    )
