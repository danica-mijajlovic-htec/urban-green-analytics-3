import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from api.errors import ApplicationError, ErrorCode
from api.schemas.errors import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)

APPLICATION_ERROR_STATUS_CODES = {
    ErrorCode.RESOURCE_NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorCode.DUPLICATE_RESOURCE: status.HTTP_409_CONFLICT,
    ErrorCode.RESOURCE_IN_USE: status.HTTP_409_CONFLICT,
    ErrorCode.INVALID_REFERENCE: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ErrorCode.DATABASE_UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def error_response(
    status_code: int,
    code: ErrorCode,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build a consistent API error response."""
    response = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            details=details or [],
        )
    )

    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(mode="json"),
        headers=headers,
    )


def handle_application_error(
    request: Request,
    exc: ApplicationError,
) -> JSONResponse:
    """Convert an application error into an HTTP response."""
    status_code = APPLICATION_ERROR_STATUS_CODES.get(exc.code)

    if status_code is None:
        logger.error("Unsupported application error code: %s", exc.code)
        return error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code=ErrorCode.INTERNAL_ERROR,
            message="An unexpected error occurred.",
        )

    return error_response(
        status_code=status_code,
        code=exc.code,
        message=exc.message,
    )


def handle_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Convert request validation errors into a standard response."""

    details = [
        ErrorDetail(
            field=".".join(str(part) for part in error["loc"]),
            message=error["msg"],
        )
        for error in exc.errors()
    ]

    return error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code=ErrorCode.VALIDATION_ERROR,
        message="Request validation failed.",
        details=details,
    )


def handle_http_error(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Convert HTTP exceptions into a standard response."""

    if isinstance(exc.detail, str) and exc.status_code < 500:
        message = exc.detail
    else:
        message = "Request failed."

    return error_response(
        status_code=exc.status_code,
        code=ErrorCode.HTTP_ERROR,
        message=message,
        headers=exc.headers,
    )


def handle_unexpected_error(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Log unexpected errors without exposing internal details."""
    logger.error("Unexpected API error", exc_info=exc)

    return error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code=ErrorCode.INTERNAL_ERROR,
        message="An unexpected error occurred.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-wide exception handlers."""
    app.add_exception_handler(
        ApplicationError,
        handle_application_error,
    )

    app.add_exception_handler(
        RequestValidationError,
        handle_validation_error,
    )

    app.add_exception_handler(
        HTTPException,
        handle_http_error,
    )

    app.add_exception_handler(
        Exception,
        handle_unexpected_error,
    )
