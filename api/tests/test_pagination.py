from typing import Annotated

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from api.error_handlers import register_error_handlers
from api.schemas.pagination import Page, PaginationParams

NUMBERS = list(range(1, 251))


def build_app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/numbers", response_model=Page[int])
    def list_numbers(params: Annotated[PaginationParams, Query()]):
        start = params.offset
        return Page[int](
            items=NUMBERS[start : start + params.limit],
            total=len(NUMBERS),
            limit=params.limit,
            offset=params.offset,
        )

    return app


@pytest.fixture
def paging_client() -> TestClient:
    return TestClient(build_app())


def test_defaults_give_first_fifty(paging_client):
    body = paging_client.get("/numbers").json()

    assert body["limit"] == 50
    assert body["offset"] == 0
    assert body["total"] == 250
    assert body["items"] == NUMBERS[:50]


def test_limit_and_offset_select_a_window(paging_client):
    body = paging_client.get("/numbers", params={"limit": 3, "offset": 10}).json()

    assert body["items"] == [11, 12, 13]
    assert body["total"] == 250


def test_offset_past_the_end_returns_empty_page_not_404(paging_client):
    response = paging_client.get("/numbers", params={"offset": 1000})

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 250


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "query.limit"),
        ({"limit": 101}, "query.limit"),
        ({"offset": -1}, "query.offset"),
        ({"limit": "many"}, "query.limit"),
    ],
)
def test_invalid_paging_is_rejected_with_the_field(paging_client, params, field):
    response = paging_client.get("/numbers", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["details"][0]["field"] == field


def test_unknown_query_parameter_is_rejected(paging_client):
    response = paging_client.get("/numbers", params={"citi_id": 3})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
