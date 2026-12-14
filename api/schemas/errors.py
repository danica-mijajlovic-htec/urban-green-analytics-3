from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    field: str | None = Field(
        default=None, description="Dotted path of the offending field."
    )
    message: str = Field(description="What is wrong with that field.")


class ErrorBody(BaseModel):
    code: str = Field(
        description="Stable machine-readable error code.",
        examples=["not_found"],
    )
    message: str = Field(
        description="Human-readable summary.",
        examples=["Farm 42 does not exist."],
    )
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Every error from the API has this shape."""

    error: ErrorBody
