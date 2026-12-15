from enum import StrEnum


class ErrorCode(StrEnum):
    """Standard API error codes."""

    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    RESOURCE_IN_USE = "RESOURCE_IN_USE"
    INVALID_REFERENCE = "INVALID_REFERENCE"
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    HTTP_ERROR = "HTTP_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ApplicationError(Exception):
    """An expected application error."""

    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
