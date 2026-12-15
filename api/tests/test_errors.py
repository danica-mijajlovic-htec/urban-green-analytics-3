from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from psycopg import errors as pg_errors
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from api.errors import (
    ConflictError,
    InvalidReferenceError,
    NotFoundError,
    RuleViolationError,
    from_integrity_error,
    register_error_handlers,
)
from api.pagination import PageParams, page_params


class Item(BaseModel):
    name: str


def _make_app():
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/not-found")
    def not_found():
        raise NotFoundError("Thing 1 not found")

    @app.get("/conflict")
    def conflict():
        raise ConflictError("Name already taken")

    @app.get("/invalid-reference")
    def invalid_reference():
        raise InvalidReferenceError("City 9 does not exist")

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    @app.post("/items")
    def create_item(item: Item):
        return item

    @app.get("/page")
    def page(params: Annotated[PageParams, Depends(page_params)]):
        return {"limit": params.limit, "offset": params.offset}

    return app


@pytest.fixture
def error_client():
    return TestClient(_make_app(), raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/not-found", 404, "not_found"),
        ("/conflict", 409, "conflict"),
        ("/invalid-reference", 422, "invalid_reference"),
    ],
)
def test_api_errors_have_the_common_shape(error_client, path, status, code):
    response = error_client.get(path)

    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"]
    assert error["details"] == []


def test_validation_error_names_the_bad_field(error_client):
    response = error_client.post("/items", json={"name": 123})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == "name"


def test_unknown_route_uses_the_common_shape(error_client):
    response = error_client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_wrong_method_uses_the_common_shape(error_client):
    response = error_client.post("/not-found")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_unexpected_error_hides_internal_details(error_client):
    response = error_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.text


def test_page_params_have_defaults(error_client):
    response = error_client.get("/page")

    assert response.json() == {"limit": 25, "offset": 0}


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_page_params_reject_out_of_range_values(error_client, query):
    response = error_client.get(f"/page?{query}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    ("cause", "error_type", "status"),
    [
        (pg_errors.UniqueViolation("duplicate"), ConflictError, 409),
        (pg_errors.ForeignKeyViolation("missing"), InvalidReferenceError, 422),
        (pg_errors.CheckViolation("out of range"), RuleViolationError, 422),
        (Exception("something else"), ConflictError, 409),
    ],
)
def test_integrity_error_names_the_right_cause(cause, error_type, status):
    error = from_integrity_error(IntegrityError("INSERT ...", {}, cause))

    assert isinstance(error, error_type)
    assert error.status_code == status
