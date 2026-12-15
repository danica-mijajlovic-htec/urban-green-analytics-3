from decimal import Decimal
from types import SimpleNamespace

import pytest

from api.data_access.reference import get_reference_repository
from api.main import API_V1_PREFIX

NAMED = {"id": 1, "name": "Herbs", "description": "Aromatic plants ..."}
ROWS = {
    f"{API_V1_PREFIX}/cities": {
        "id": 1,
        "name": "Berlin",
        "region": "Berlin",
        "country": "Germany",
    },
    f"{API_V1_PREFIX}/infrastructure-types": NAMED,
    f"{API_V1_PREFIX}/growing-system-types": NAMED,
    f"{API_V1_PREFIX}/crop-categories": NAMED,
    f"{API_V1_PREFIX}/sensor-types": {
        "id": 1,
        "name": "Temperature",
        "description": "Ambient temperature",
        "unit": "°C",
        "normal_min": Decimal("18.00"),
        "normal_max": Decimal("25.00"),
    },
}


class FakeReferenceRepository:
    calls: list[tuple[int, int]] = []

    def _page(self, path, limit, offset):
        type(self).calls.append((limit, offset))
        return [SimpleNamespace(**ROWS[path])], 5

    def list_cities(self, limit, offset):
        return self._page(f"{API_V1_PREFIX}/cities", limit, offset)

    def list_infrastructure_types(self, limit, offset):
        return self._page(f"{API_V1_PREFIX}/infrastructure-types", limit, offset)

    def list_growing_system_types(self, limit, offset):
        return self._page(f"{API_V1_PREFIX}/growing-system-types", limit, offset)

    def list_sensor_types(self, limit, offset):
        return self._page(f"{API_V1_PREFIX}/sensor-types", limit, offset)

    def list_crop_categories(self, limit, offset):
        return self._page(f"{API_V1_PREFIX}/crop-categories", limit, offset)


@pytest.fixture
def reference_client(client):
    FakeReferenceRepository.calls = []
    client.app.dependency_overrides[get_reference_repository] = FakeReferenceRepository
    return client


@pytest.mark.parametrize("path", list(ROWS))
def test_lists_return_a_page(reference_client, path):
    response = reference_client.get(path)

    body = response.json()
    assert response.status_code == 200
    assert body["total"] == 5
    assert (body["limit"], body["offset"]) == (25, 0)
    assert body["items"][0]["name"] == ROWS[path]["name"]


def test_sensor_type_range_is_a_number(reference_client):
    item = reference_client.get(f"{API_V1_PREFIX}/sensor-types").json()["items"][0]

    assert item["normal_min"] == 18.0
    assert item["normal_max"] == 25.0


def test_limit_and_offset_reach_the_repository(reference_client):
    reference_client.get(f"{API_V1_PREFIX}/cities?limit=10&offset=20")

    assert FakeReferenceRepository.calls == [(10, 20)]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=abc"])
def test_bad_pagination_is_rejected(reference_client, query):
    response = reference_client.get(f"{API_V1_PREFIX}/cities?{query}")

    body = response.json()
    assert response.status_code == 422
    assert body["code"] == "validation_error"
    assert body["details"][0]["field"].startswith("query.")
    assert FakeReferenceRepository.calls == []
