from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.data_access.models.farm import Farm
from api.errors import ApplicationError, ErrorCode
from api.main import app
from api.routers.farms import get_farm_store
from api.services.farms import FarmStore


@pytest.fixture
def farm_data():
    return {
        "name": "Test Farm",
        "street_address": "Main Street 15",
        "city_id": 1,
        "latitude": "52.520000",
        "longitude": "13.405000",
        "infrastructure_type_id": 1,
        "growing_system_type_id": 1,
        "floor_area_sq_m": 200,
        "growing_beds": 40,
    }


@pytest.fixture
def farm_client(farm_data):
    farm = Farm(
        **farm_data,
        id=1,
        created_at=1000,
        updated_at=1000,
        is_deleted=False,
        city=None,
        infrastructure_type=None,
        growing_system_type=None,
    )

    store = Mock(spec=FarmStore)
    store.get_farm.return_value = farm
    store.list_farms.return_value = ([farm], 1)
    store.create_farm.return_value = farm
    store.update_farm.return_value = farm
    store.reference_exists.return_value = True
    store.farm_has_sensors.return_value = False
    store.farm_has_user_permissions.return_value = False

    app.dependency_overrides[get_farm_store] = lambda: store

    try:
        yield TestClient(app), store
    finally:
        app.dependency_overrides.pop(get_farm_store, None)


def test_list_farms(farm_client):
    client, store = farm_client

    response = client.get("/v1/farms?limit=10&offset=0&city_id=1&name=Test")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["name"] == "Test Farm"

    filters = store.list_farms.call_args.kwargs

    assert filters["city_id"] == 1
    assert filters["name"] == "Test"
    assert filters["limit"] == 10


def test_get_farm(farm_client):
    client, _ = farm_client

    response = client.get("/v1/farms/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_missing_farm(farm_client, method):
    client, store = farm_client
    store.get_farm.return_value = None

    kwargs = {"json": {"name": "Updated"}} if method == "patch" else {}

    response = getattr(client, method)("/v1/farms/999", **kwargs)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_create_farm(farm_client, farm_data):
    client, store = farm_client

    response = client.post("/v1/farms", json=farm_data)

    assert response.status_code == 201
    assert response.headers["Location"].endswith("/v1/farms/1")
    assert store.reference_exists.call_count == 3
    store.create_farm.assert_called_once()
    store.commit.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("latitude", 91),
        ("longitude", -181),
        ("floor_area_sq_m", 0),
        ("growing_beds", -1),
        ("city_id", 0),
        ("created_at", 100),
    ],
)
def test_invalid_farm_data(farm_client, farm_data, field, value):
    client, store = farm_client
    farm_data[field] = value

    response = client.post("/v1/farms", json=farm_data)

    assert response.status_code == 422
    store.create_farm.assert_not_called()


def test_invalid_reference(farm_client, farm_data):
    client, store = farm_client
    store.reference_exists.return_value = False

    response = client.post("/v1/farms", json=farm_data)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"
    store.create_farm.assert_not_called()


def test_duplicate_farm(farm_client, farm_data):
    client, store = farm_client

    store.create_farm.side_effect = ApplicationError(
        ErrorCode.DUPLICATE_RESOURCE,
        "Farm name already exists.",
    )

    response = client.post("/v1/farms", json=farm_data)

    assert response.status_code == 409


def test_patch_farm(farm_client):
    client, store = farm_client

    response = client.patch(
        "/v1/farms/1",
        json={"name": "Updated Farm"},
    )

    assert response.status_code == 200

    patch = store.update_farm.call_args.args[1]

    assert patch == {"name": "Updated Farm"}
    store.commit.assert_called_once()

    store.reference_exists.assert_not_called()


def test_patch_invalid_reference(farm_client):
    client, store = farm_client
    store.reference_exists.return_value = False

    response = client.patch(
        "/v1/farms/1",
        json={"city_id": 999},
    )

    assert response.status_code == 422
    store.update_farm.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [{}, {"name": None}, {"created_at": 123}],
)
def test_invalid_patch(farm_client, payload):
    client, store = farm_client

    response = client.patch("/v1/farms/1", json=payload)

    assert response.status_code == 422
    store.update_farm.assert_not_called()


@pytest.mark.parametrize(
    "dependency",
    ["farm_has_sensors", "farm_has_user_permissions"],
)
def test_delete_farm_in_use(farm_client, dependency):
    client, store = farm_client

    getattr(store, dependency).return_value = True

    response = client.delete("/v1/farms/1")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_IN_USE"
    store.delete_farm.assert_not_called()


def test_delete_farm(farm_client):
    client, store = farm_client

    response = client.delete("/v1/farms/1")

    assert response.status_code == 204
    assert response.content == b""
    store.delete_farm.assert_called_once()
    store.commit.assert_called_once()


def test_farm_store_dependency():
    session = Mock()

    store = get_farm_store(session)

    assert store.session is session


def test_unversioned_farms_route(farm_client):
    client, _ = farm_client

    assert client.get("/farms").status_code == 404
