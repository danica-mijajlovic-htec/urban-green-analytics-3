from typing import Annotated

import pytest
from fastapi import FastAPI, HTTPException, Query
from fastapi.testclient import TestClient

from api.error_handlers import register_exception_handlers
from api.errors import ApplicationError, ErrorCode
from api.main import app
from api.schemas.common import PaginationParams


@pytest.fixture
def error_client():
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/application/{code}")
    def application_error(code: ErrorCode):
        raise ApplicationError(code, "Application error.")

    @test_app.get("/validation")
    def validation_error(
        params: Annotated[PaginationParams, Query()],
    ):
        return params

    @test_app.get("/http-server-error")
    def http_server_error():
        raise HTTPException(
            status_code=500,
            detail="Private server information.",
        )

    @test_app.get("/unexpected")
    def unexpected_error():
        raise RuntimeError("Private implementation detail.")

    with TestClient(
        test_app,
        raise_server_exceptions=False,
    ) as client:
        yield client


@pytest.mark.parametrize(
    ("code", "expected_status"),
    [
        (ErrorCode.RESOURCE_NOT_FOUND, 404),
        (ErrorCode.DUPLICATE_RESOURCE, 409),
        (ErrorCode.RESOURCE_IN_USE, 409),
        (ErrorCode.INVALID_REFERENCE, 422),
        (ErrorCode.DATABASE_UNAVAILABLE, 503),
    ],
)
def test_application_errors(error_client, code, expected_status):
    response = error_client.get(f"/application/{code.value}")

    assert response.status_code == expected_status

    assert response.json() == {
        "error": {
            "code": code.value,
            "message": "Application error.",
            "details": [],
        }
    }


def test_unsupported_application_error(error_client):
    response = error_client.get("/application/HTTP_ERROR")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }


def test_validation_error(error_client):
    response = error_client.get("/validation?limit=150&offset=-5")

    assert response.status_code == 422

    error = response.json()["error"]

    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "Request validation failed."
    assert len(error["details"]) == 2

    fields = {detail["field"] for detail in error["details"]}

    assert fields == {"query.limit", "query.offset"}


def test_unknown_endpoint(error_client):
    response = error_client.get("/unknown")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "HTTP_ERROR",
            "message": "Not Found",
            "details": [],
        }
    }


def test_method_not_allowed(error_client):
    response = error_client.post("/validation")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "HTTP_ERROR"
    assert response.headers["allow"] == "GET"


def test_http_server_error_hides_details(error_client):
    response = error_client.get("/http-server-error")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "HTTP_ERROR"
    assert response.json()["error"]["message"] == "Request failed."
    assert "Private server information" not in response.text


def test_unexpected_error(error_client, caplog):
    response = error_client.get("/unexpected")

    assert response.status_code == 500

    assert response.json() == {
        "error": {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "details": [],
        }
    }

    assert "Private implementation detail" not in response.text
    assert "Unexpected API error" in caplog.text


def test_main_app_uses_error_handlers():
    client = TestClient(app)

    response = client.get("/nonexistent")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "HTTP_ERROR"
