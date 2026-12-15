from pydantic import BaseModel, ConfigDict, Field


class PaginationParams(BaseModel):
    """Common query parameters for paginated endpoints."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of items to return.",
    )

    offset: int = Field(
        default=0,
        ge=0,
        description="Number of items to skip.",
    )


class PaginatedResponse[T](BaseModel):
    """Paginated collection of resources."""

    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
