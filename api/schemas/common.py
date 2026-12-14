from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    field: str | None = Field(
        default=None,
        description="The input that caused the error, if any.",
        examples=["location.latitude"],
    )
    message: str = Field(examples=["Input should be less than or equal to 90"])


class ErrorBody(BaseModel):
    code: str = Field(
        description="Stable, machine-readable error code", examples=["not_found"]
    )
    message: str = Field(
        description="Human-readable explanation.", examples=["Farm 999 not found."]
    )
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Shape of every error the API returns"""

    error: ErrorBody


class Page[ItemT](BaseModel):
    """One page of a list of items"""

    items: list[ItemT]
    total: int = Field(description="Number of matching items on all pages")
    limit: int = Field(description="Maximum number of items per page")
    offset: int = Field(description="Number of items skipped")
