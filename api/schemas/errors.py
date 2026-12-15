from pydantic import BaseModel, Field

from api.errors import ErrorCode


class ErrorDetail(BaseModel):
    """Details about an individual validation error."""

    field: str
    message: str


class ErrorBody(BaseModel):
    """Standard application error information."""

    code: ErrorCode
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Standard API error response."""

    error: ErrorBody
