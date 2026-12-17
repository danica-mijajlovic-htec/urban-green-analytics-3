from typing import Any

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


ERROR_DESCRIPTIONS = {
    404: "The resource does not exist, or has been deleted.",
    409: "The request conflicts with existing data.",
    422: "The request is invalid.",
}


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Describe error responses so /docs shows our error format."""
    return {
        code: {"model": ErrorResponse, "description": ERROR_DESCRIPTIONS[code]}
        for code in codes
    }


ERROR_DESCRIPTIONS = {
    401: "Missing, invalid or expired token, or wrong login.",
    404: "The resource does not exist, or has been deleted.",
    409: "The request conflicts with existing data.",
    422: "The request is invalid.",
}
