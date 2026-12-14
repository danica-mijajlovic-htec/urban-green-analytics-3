from typing import Annotated

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient

from api.schemas.pagination import Page, PageParams

app = FastAPI()


@app.get("/numbers")
def numbers(page: Annotated[PageParams, Query()]) -> Page[int]:
    return Page(items=[1, 2], total=2, limit=page.limit, offset=page.offset)


client = TestClient(app)


def test_default_page_is_first_twenty() -> None:
    response = client.get("/numbers")

    assert response.status_code == 200
    assert response.json() == {
        "items": [1, 2],
        "total": 2,
        "limit": 20,
        "offset": 0,
    }


def test_client_can_choose_the_page() -> None:
    response = client.get("/numbers?limit=100&offset=40")

    assert response.json()["limit"] == 100
    assert response.json()["offset"] == 40


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_page_outside_the_limits_is_rejected(query: str) -> None:
    response = client.get(f"/numbers?{query}")

    assert response.status_code == 422
