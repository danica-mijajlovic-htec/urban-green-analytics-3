from pydantic import BaseModel, ConfigDict, Field

DEFAULT_LIMIT = 50
MAX_LIMIT = 100


class PaginationParams(BaseModel):
    """Query parameters shared by every list endpoint."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(
        default=DEFAULT_LIMIT,
        ge=1,
        le=MAX_LIMIT,
        description="Maximum number of items to return.",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of items to skip before the first one returned.",
    )


class Page[T](BaseModel):
    """One page of a list, with the size of the whole list."""

    items: list[T]
    total: int = Field(
        ge=0, description="Number of items across all pages, after filtering."
    )
    limit: int = Field(description="The limit that was applied.")
    offset: int = Field(description="The offset that was applied.")
