import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.errors import (
    ConflictError,
    NotFoundError,
    UnknownReferenceError,
    register_error_handlers,
)

app = FastAPI()
register_error_handlers(app)


@app.get("/not-found")
def not_found() -> None:
    raise NotFoundError("Farm 7 does not exist.")


@app.get("/conflict")
def conflict() -> None:
    raise ConflictError("A farm with this name already exists.")


@app.get("/unknown-reference")
def unknown_reference() -> None:
    raise UnknownReferenceError("Sensor type 'Wind' does not exist.")


@app.get("/items")
def items(limit: int) -> dict[str, int]:
    return {"limit": limit}


client = TestClient(app)


@pytest.mark.parametrize(
    ("path", "status", "title", "detail"),
    [
        ("/not-found", 404, "Resource not found", "Farm 7 does not exist."),
        (
            "/conflict",
            409,
            "Conflict",
            "A farm with this name already exists.",
        ),
        (
            "/unknown-reference",
            422,
            "Unknown reference",
            "Sensor type 'Wind' does not exist.",
        ),
    ],
)
def test_app_errors_are_problem_details(
    path: str, status: int, title: str, detail: str
) -> None:
    response = client.get(path)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": path,
    }


def test_invalid_request_lists_the_invalid_fields() -> None:
    response = client.get("/items?limit=abc")

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["title"] == "Invalid request"
    assert body["errors"][0]["field"] == "query.limit"


def test_unknown_path_is_problem_details() -> None:
    response = client.get("/no-such-path")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["title"] == "Not Found"
