import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from api.error_handlers import register_error_handlers
from api.exceptions import ConflictError, NotFoundError, UnprocessableError


class Item(BaseModel):
    name: str
    count: int


class FakeDatabaseError(Exception):
    def __init__(self, sqlstate: str):
        super().__init__(f"SQLSTATE {sqlstate}")
        self.sqlstate = sqlstate


def build_app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/app-error/{kind}")
    def raise_app_error(kind: str):
        errors = {
            "not_found": NotFoundError("Farm 42 does not exist."),
            "conflict": ConflictError(
                "Name taken.", [{"field": "body.name", "message": "taken"}]
            ),
            "unprocessable": UnprocessableError("Bad reference."),
        }
        raise errors[kind]

    @app.post("/items")
    def create_item(item: Item):
        return item

    @app.get("/integrity/{sqlstate}")
    def raise_integrity_error(sqlstate: str):
        raise IntegrityError("INSERT ...", {}, FakeDatabaseError(sqlstate))

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    return app


@pytest.fixture
def error_client() -> TestClient:
    return TestClient(build_app(), raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("kind", "status_code"),
    [("not_found", 404), ("conflict", 409), ("unprocessable", 422)],
)
def test_app_errors_use_their_status_and_code(error_client, kind, status_code):
    response = error_client.get(f"/app-error/{kind}")

    assert response.status_code == status_code
    assert response.json()["error"]["code"] == kind


def test_app_error_body_has_message_and_details(error_client):
    response = error_client.get("/app-error/conflict")

    assert response.json() == {
        "error": {
            "code": "conflict",
            "message": "Name taken.",
            "details": [{"field": "body.name", "message": "taken"}],
        }
    }


def test_invalid_body_lists_every_bad_field(error_client):
    response = error_client.post("/items", json={"count": "many"})

    body = response.json()["error"]
    assert response.status_code == 422
    assert body["code"] == "validation_error"
    fields = {detail["field"] for detail in body["details"]}
    assert fields == {"body.name", "body.count"}


def test_unknown_route_uses_the_error_format(error_client):
    response = error_client.get("/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_wrong_method_keeps_allow_header(error_client):
    response = error_client.delete("/items")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert "POST" in response.headers["allow"]


@pytest.mark.parametrize(
    ("sqlstate", "status_code", "code"),
    [
        ("23505", 409, "conflict"),
        ("23503", 422, "unprocessable"),
        ("23514", 422, "unprocessable"),
        ("99999", 500, "internal_error"),
    ],
)
def test_integrity_errors_map_by_sqlstate(error_client, sqlstate, status_code, code):
    response = error_client.get(f"/integrity/{sqlstate}")

    assert response.status_code == status_code
    assert response.json()["error"]["code"] == code


def test_unexpected_error_does_not_leak_details(error_client):
    response = error_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret" not in response.text


def test_real_app_uses_the_error_format(client: TestClient):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
