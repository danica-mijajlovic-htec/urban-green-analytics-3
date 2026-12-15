import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import errors as pg_errors
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.schemas.common import ErrorBody, ErrorDetail, ErrorResponse

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Base for errors the API reports to the client on purpose"""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, details: list[ErrorDetail] | None = None):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(ApiError):
    status_code = 404
    code = "not_found"


class ConflictError(ApiError):
    status_code = 409
    code = "conflict"


class InvalidReferenceError(ApiError):
    status_code = 422
    code = "invalid_reference"


class RuleViolationError(ApiError):
    status_code = 422
    code = "validation_error"


HTTP_CODES = {
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
}


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
):
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details or [])
    )
    return JSONResponse(
        status_code=status_code, content=body.model_dump(), headers=headers
    )


async def _handle_api_error(request: Request, exc: ApiError):
    return _error_response(exc.status_code, exc.code, exc.message, exc.details)


async def _handle_validation_error(request: Request, exc: RequestValidationError):
    details = [
        ErrorDetail(
            field=".".join(str(part) for part in error["loc"][1:]) or None,
            message=error["msg"],
        )
        for error in exc.errors()
    ]
    return _error_response(
        422, "validation_error", "The request contains invalid data", details
    )


async def _handle_http_error(request: Request, exc: StarletteHTTPException):
    code = HTTP_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return _error_response(exc.status_code, code, message, headers=exc.headers)


async def _handle_unexpected_error(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error_response(500, "internal_error", "Something went wrong on our side")


def register_error_handlers(app: FastAPI):
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)


def from_integrity_error(exc: IntegrityError) -> ApiError:
    """Turn a database constraint violation into
    the matching client error."""
    cause = exc.orig
    constraint = getattr(getattr(cause, "diag", None), "constraint_name", None)
    details = (
        [ErrorDetail(message=f"Violated constraint: {constraint}.")]
        if constraint
        else []
    )
    if isinstance(cause, pg_errors.UniqueViolation):
        return ConflictError("A value that must be unique is already taken.", details)
    if isinstance(cause, pg_errors.ForeignKeyViolation):
        return InvalidReferenceError("A referenced record does not exist.", details)
    if isinstance(cause, pg_errors.CheckViolation):
        return RuleViolationError("A value breaks a database rule.", details)
    return ConflictError("The change conflicts with existing data.", details)
