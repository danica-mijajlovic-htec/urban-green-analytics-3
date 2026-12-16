from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.reference import get_reference_repository
from api.main import app


def named(n: int):
    return SimpleNamespace(id=n, name=f"Value {n}", description=f"About {n}.")


ROWS = {
    "sensor-types": [
        SimpleNamespace(
            id=1,
            name="Temperature",
            description="Air temperature.",
            unit="°C",
            normal_min=Decimal("18.00"),
            normal_max=Decimal("26.00"),
        )
    ],
    "crop-categories": [named(1), named(2)],
    "quality-grades": [named(1), named(2)],
    "infrastructure-types": [named(1)],
    "growing-system-types": [named(1)],
    "cities": [
        SimpleNamespace(id=n, name=f"City {n}", region="R", country="C")
        for n in (1, 2, 3)
    ],
}


class FakeReferenceStore:
    def list_reference(self, kind, *, limit, offset):
        rows = ROWS[kind]
        return rows[offset : offset + limit], len(rows)


@pytest.fixture
def reference_client(client: TestClient) -> TestClient:
    app.dependency_overrides[get_reference_repository] = FakeReferenceStore
    return client


@pytest.mark.parametrize("kind", list(ROWS))
def test_each_list_returns_a_page(reference_client, kind):
    response = reference_client.get(f"/v1/{kind}")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == len(ROWS[kind])
    assert body["limit"] == 50
    assert len(body["items"]) == len(ROWS[kind])


def test_sensor_types_expose_unit_and_numeric_range(reference_client):
    item = reference_client.get("/v1/sensor-types").json()["items"][0]

    assert item == {
        "id": 1,
        "name": "Temperature",
        "description": "Air temperature.",
        "unit": "°C",
        "normal_min": 18.0,
        "normal_max": 26.0,
    }


def test_cities_expose_region_and_country(reference_client):
    item = reference_client.get("/v1/cities").json()["items"][0]

    assert item == {"id": 1, "name": "City 1", "region": "R", "country": "C"}


def test_lists_are_paginated(reference_client):
    body = reference_client.get("/v1/cities", params={"limit": 2, "offset": 2}).json()

    assert [c["id"] for c in body["items"]] == [3]
    assert body["total"] == 3


@pytest.mark.parametrize("kind", list(ROWS))
def test_lists_reject_bad_paging(reference_client, kind):
    response = reference_client.get(f"/v1/{kind}", params={"limit": 0})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "query.limit"
