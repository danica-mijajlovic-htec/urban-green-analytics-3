from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from api.data_access.reference import get_reference_repository
from api.main import app
from api.models import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    QualityGrade,
    SensorType,
)

ROWS = {
    City: [
        City(id=1, name="Berlin", region="Berlin", country="Germany"),
        City(id=2, name="Munich", region="Bavaria", country="Germany"),
    ],
    InfrastructureType: [
        InfrastructureType(id=1, name="Rooftop", description="On a roof.")
    ],
    GrowingSystemType: [
        GrowingSystemType(id=1, name="Hydroponic", description="In water.")
    ],
    SensorType: [
        SensorType(
            id=1,
            name="Temperature",
            description="Air temperature.",
            unit="°C",
            normal_min=Decimal("15.00"),
            normal_max=Decimal("30.00"),
        )
    ],
    CropCategory: [CropCategory(id=1, name="Herbs", description="Herbs.")],
    QualityGrade: [QualityGrade(id=1, name="A", description="Best quality.")],
}


class FakeReferenceStore:
    """In-memory stand-in for ReferenceRepository."""

    def list(self, model, page):
        rows = ROWS[model]
        return rows[page.offset : page.offset + page.limit], len(rows)


@pytest.fixture
def store(client: TestClient) -> FakeReferenceStore:
    fake = FakeReferenceStore()
    app.dependency_overrides[get_reference_repository] = lambda: fake
    return fake


@pytest.mark.parametrize(
    ("path", "first_item"),
    [
        (
            "/v1/cities",
            {"id": 1, "name": "Berlin", "region": "Berlin", "country": "Germany"},
        ),
        (
            "/v1/infrastructure-types",
            {"id": 1, "name": "Rooftop", "description": "On a roof."},
        ),
        (
            "/v1/growing-system-types",
            {"id": 1, "name": "Hydroponic", "description": "In water."},
        ),
        (
            "/v1/sensor-types",
            {
                "id": 1,
                "name": "Temperature",
                "description": "Air temperature.",
                "unit": "°C",
                "normal_min": 15.0,
                "normal_max": 30.0,
            },
        ),
        (
            "/v1/crop-categories",
            {"id": 1, "name": "Herbs", "description": "Herbs."},
        ),
        (
            "/v1/quality-grades",
            {"id": 1, "name": "A", "description": "Best quality."},
        ),
    ],
)
def test_reference_list_returns_its_values(client, store, path, first_item):
    response = client.get(path)

    assert response.status_code == 200
    body = response.json()
    assert body["items"][0] == first_item
    assert body["limit"] == 25
    assert body["offset"] == 0


def test_reference_list_is_paginated(client, store):
    body = client.get("/v1/cities?limit=1&offset=1").json()

    assert [city["name"] for city in body["items"]] == ["Munich"]
    assert body["total"] == 2


def test_reference_list_rejects_an_invalid_limit(client, store):
    response = client.get("/v1/cities?limit=0")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_reference_values_cannot_be_created(client, store):
    response = client.post("/v1/cities", json={"name": "Paris"})

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
