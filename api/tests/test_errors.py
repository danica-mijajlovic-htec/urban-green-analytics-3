import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from api.errors import ConflictError, NotFoundError, register_error_handlers


class FakeDriverError(Exception):
    def __init__(self, sqlstate: str):
        super().__init__("driver message with secret detail")
        self.sqlstate = sqlstate


@pytest.fixture
def error_client() -> TestClient:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/not-found")
    def not_found():
        raise NotFoundError("Farm 7 not found")

    @app.get("/conflict")
    def conflict():
        raise ConflictError("Name already used")

    @app.get("/unexpected-error")
    def unexpected_error():
        raise RuntimeError("secret internal detail")

    @app.get("/integrity/{sqlstate}")
    def integrity(sqlstate: str):
        raise IntegrityError("INSERT INTO x", {}, FakeDriverError(sqlstate))

    return TestClient(app, raise_server_exceptions=False)


def test_not_found_uses_the_shared_format(error_client):
    response = error_client.get("/not-found")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Farm 7 not found",
        "details": None,
    }


def test_conflict_is_a_409(error_client):
    response = error_client.get("/conflict")

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_unknown_url_uses_the_shared_format(error_client):
    response = error_client.get("/invalid-url")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Not Found",
        "details": None,
    }


def test_unexpected_error_hides_the_cause(error_client):
    response = error_client.get("/unexpected-error")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_error",
        "message": "Internal server error",
        "details": None,
    }


@pytest.mark.parametrize(
    ("sqlstate", "status_code", "code"),
    [
        ("23505", 409, "conflict"),
        ("23503", 422, "invalid_reference"),
        ("23514", 422, "validation_error"),
        ("23502", 500, "internal_error"),
    ],
)
def test_integrity_errors_become_client_errors(
    error_client, sqlstate, status_code, code
):
    response = error_client.get(f"/integrity/{sqlstate}")

    assert response.status_code == status_code
    assert response.json()["code"] == code
    assert "secret detail" not in response.text
