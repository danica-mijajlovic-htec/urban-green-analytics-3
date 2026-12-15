from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

PROBLEM_JSON = "application/problem+json"


class AppError(Exception):
    """Base for errors the services and repositories raise."""

    status = 500
    title = "Internal server error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    status = 404
    title = "Resource not found"


class ConflictError(AppError):
    status = 409
    title = "Conflict"


class UnknownReferenceError(AppError):
    status = 422
    title = "Unknown reference"


class InvalidValueError(AppError):
    status = 422
    title = "Invalid value"


def problem(
    request: Request, status: int, title: str, detail: str, **extra: object
) -> JSONResponse:
    """Build a Problem Details response."""
    body = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        **extra,
    }
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return problem(request, exc.status, exc.title, exc.detail)


async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return problem(
        request,
        422,
        "Invalid request",
        "The request has invalid fields.",
        errors=errors,
    )


async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    title = HTTPStatus(exc.status_code).phrase
    return problem(request, exc.status_code, title, str(exc.detail))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(HTTPException, handle_http_error)
