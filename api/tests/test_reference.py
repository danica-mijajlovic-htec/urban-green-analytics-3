from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.reference import get_reference_repository
from api.main import app

LOOKUP = SimpleNamespace(name="Leafy Greens", description="Salad crops")
SENSOR_TYPE = SimpleNamespace(
    name="Temperature",
    description="Air temperature",
    unit="C",
    normal_min=18,
    normal_max=26,
)
CITY = SimpleNamespace(id=1, name="Berlin", region="Berlin", country="Germany")


class FakeReferenceRepository:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def _rows(self, row: object, limit: int, offset: int):
        self.calls.append((limit, offset))
        return [row], 7

    def list_sensor_types(self, limit: int, offset: int):
        return self._rows(SENSOR_TYPE, limit, offset)

    def list_crop_categories(self, limit: int, offset: int):
        return self._rows(LOOKUP, limit, offset)

    def list_infrastructure_types(self, limit: int, offset: int):
        return self._rows(LOOKUP, limit, offset)

    def list_growing_system_types(self, limit: int, offset: int):
        return self._rows(LOOKUP, limit, offset)

    def list_cities(self, limit: int, offset: int):
        return self._rows(CITY, limit, offset)

    def list_quality_grades(self, limit: int, offset: int):
        return self._rows(LOOKUP, limit, offset)


LOOKUP_JSON = {"name": "Leafy Greens", "description": "Salad crops"}


@pytest.mark.parametrize(
    ("path", "item"),
    [
        (
            "/v1/sensor-types",
            {
                "name": "Temperature",
                "description": "Air temperature",
                "unit": "C",
                "normal_min": 18.0,
                "normal_max": 26.0,
            },
        ),
        ("/v1/crop-categories", LOOKUP_JSON),
        ("/v1/infrastructure-types", LOOKUP_JSON),
        ("/v1/growing-system-types", LOOKUP_JSON),
        ("/v1/quality-grades", LOOKUP_JSON),
        (
            "/v1/cities",
            {"id": 1, "name": "Berlin", "region": "Berlin", "country": "Germany"},
        ),
    ],
)
def test_reference_list_returns_the_requested_page(
    client: TestClient, path: str, item: dict[str, object]
) -> None:
    repository = FakeReferenceRepository()
    app.dependency_overrides[get_reference_repository] = lambda: repository

    response = client.get(f"{path}?limit=5&offset=10")

    assert response.status_code == 200
    assert response.json() == {
        "items": [item],
        "total": 7,
        "limit": 5,
        "offset": 10,
    }
    assert repository.calls == [(5, 10)]


@pytest.mark.parametrize(
    "path",
    [
        "/v1/sensor-types",
        "/v1/crop-categories",
        "/v1/infrastructure-types",
        "/v1/growing-system-types",
        "/v1/cities",
        "/v1/quality-grades",
    ],
)
def test_reference_list_rejects_a_page_over_the_limit(
    client: TestClient, path: str
) -> None:
    response = client.get(f"{path}?limit=101")

    assert response.status_code == 422


def list_quality_grades(self, limit: int, offset: int):
    return self._rows(LOOKUP, limit, offset)
