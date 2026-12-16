from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.data_access.reference import ReferenceRepository
from api.main import app
from api.routers.reference import get_reference_store
from api.services.reference import ReferenceStore


@pytest.fixture
def reference_client():
    store = Mock(spec=ReferenceStore)

    app.dependency_overrides[get_reference_store] = lambda: store

    try:
        yield TestClient(app), store
    finally:
        app.dependency_overrides.pop(get_reference_store, None)


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("cities", "list_cities"),
        ("infrastructure-types", "list_infrastructure_types"),
        ("growing-system-types", "list_growing_system_types"),
        ("sensor-types", "list_sensor_types"),
        ("crop-categories", "list_crop_categories"),
    ],
)
def test_reference_endpoints(reference_client, path, method):
    client, store = reference_client

    fetch = getattr(store, method)
    fetch.return_value = ([], 0)

    response = client.get(f"/v1/{path}?limit=2&offset=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "limit": 2,
        "offset": 1,
    }

    fetch.assert_called_once_with(2, 1)


def test_invalid_pagination(reference_client):
    client, store = reference_client

    response = client.get("/v1/cities?limit=101")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    store.list_cities.assert_not_called()


def test_unversioned_route_is_not_available(reference_client):
    client, _ = reference_client

    assert client.get("/cities").status_code == 404


def test_reference_store_dependency():
    session = Mock()

    store = get_reference_store(session)

    assert isinstance(store, ReferenceRepository)
    assert store.session is session


def test_city_row_is_converted_to_api_response(reference_client):
    from api.data_access.models.reference import City

    client, store = reference_client

    city = City(
        id=1,
        name="Belgrade",
        region="Belgrade",
        country="Serbia",
        created_at=1000,
        updated_at=1000,
        is_deleted=False,
    )

    store.list_cities.return_value = ([city], 1)

    response = client.get("/v1/cities")

    assert response.status_code == 200

    body = response.json()

    assert body["total"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == 1
    assert body["items"][0]["name"] == "Belgrade"
    assert body["items"][0]["country"] == "Serbia"

    store.list_cities.assert_called_once_with(20, 0)
