import pytest
from fastapi.testclient import TestClient

from api.data_access.harvests import get_harvest_repository
from api.main import app
from api.tests.fake_harvest_store import FakeHarvestStore

URL = "/v1/harvests"

VALID_HARVEST = {
    "farm_id": 1,
    "crop_id": 1,
    "quality_grade_id": 1,
    "weight_kg": 25.50,
    "harvested_at": 100,
}


@pytest.fixture
def harvest_store(client: TestClient) -> FakeHarvestStore:
    store = FakeHarvestStore()

    app.dependency_overrides[get_harvest_repository] = lambda: store

    return store


def test_create_harvest(client, harvest_store):
    response = client.post(URL, json=VALID_HARVEST)

    assert response.status_code == 201

    body = response.json()

    assert body["farm"]["id"] == 1
    assert body["crop"]["id"] == 1
    assert body["quality_grade"]["id"] == 1
    assert body["weight_kg"] == 25.50
    assert body["harvested_at"] == 100
    assert body["created_at"] == body["updated_at"]
    assert response.headers["location"].endswith(f"{URL}/{body['id']}")


def test_get_harvest(client, harvest_store):
    created = client.post(URL, json=VALID_HARVEST).json()

    response = client.get(f"{URL}/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_list_harvests(client, harvest_store):
    client.post(URL, json=VALID_HARVEST)

    response = client.get(URL)

    assert response.status_code == 200

    body = response.json()

    assert body["total"] == 1
    assert body["limit"] == 50
    assert body["offset"] == 0
    assert len(body["items"]) == 1


def test_list_forwards_query_parameters(client, harvest_store):
    params = {
        "farm_id": 1,
        "crop_id": 2,
        "quality_grade_id": 1,
        "harvested_from": 100,
        "harvested_to": 500,
        "sort_by": "weight_kg",
        "sort_order": "asc",
        "limit": 5,
        "offset": 10,
    }

    response = client.get(URL, params=params)

    assert response.status_code == 200
    assert harvest_store.last_list_params == params


def test_update_harvest(client, harvest_store):
    created = client.post(URL, json=VALID_HARVEST).json()

    response = client.patch(
        f"{URL}/{created['id']}",
        json={"weight_kg": 40.50},
    )

    assert response.status_code == 200

    body = response.json()

    assert body["weight_kg"] == 40.50
    assert body["created_at"] == created["created_at"]
    assert body["harvested_at"] == created["harvested_at"]
    assert body["farm"] == created["farm"]


def test_delete_harvest(client, harvest_store):
    created = client.post(URL, json=VALID_HARVEST).json()
    harvest_id = created["id"]

    response = client.delete(f"{URL}/{harvest_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert harvest_store.harvests[harvest_id].is_deleted is True

    assert client.get(f"{URL}/{harvest_id}").status_code == 404

    page = client.get(URL).json()
    assert page["total"] == 0
    assert page["items"] == []


@pytest.mark.parametrize(
    "method",
    ["GET", "PATCH", "DELETE"],
)
def test_unknown_harvest_returns_404(client, harvest_store, method):
    path = f"{URL}/999"

    if method == "PATCH":
        response = client.patch(path, json={"weight_kg": 10})
    else:
        response = client.request(method, path)

    assert response.status_code == 404


@pytest.mark.parametrize(
    "field",
    ["id", "created_at", "updated_at", "is_deleted"],
)
def test_create_rejects_system_fields(client, harvest_store, field):
    response = client.post(
        URL,
        json={**VALID_HARVEST, field: 1},
    )

    assert response.status_code == 422
    assert not harvest_store.harvests


@pytest.mark.parametrize(
    "field",
    ["id", "created_at", "updated_at", "is_deleted"],
)
def test_update_rejects_system_fields(client, harvest_store, field):
    created = client.post(URL, json=VALID_HARVEST).json()

    response = client.patch(
        f"{URL}/{created['id']}",
        json={field: 1},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "changes",
    [
        {"farm_id": 0},
        {"crop_id": -1},
        {"quality_grade_id": 999},
        {"weight_kg": 0},
        {"weight_kg": -10},
        {"weight_kg": 12.345},
        {"weight_kg": 10000000000},
        {"harvested_at": -1},
        {"harvested_at": 2**63},
        {"harvested_at": 2**63 - 1},
    ],
)
def test_invalid_create_body(client, harvest_store, changes):
    response = client.post(
        URL,
        json={**VALID_HARVEST, **changes},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"farm_id": None},
        {"crop_id": None},
        {"quality_grade_id": None},
        {"weight_kg": None},
        {"harvested_at": None},
        {"weight_kg": -1},
        {"weight_kg": 12.345},
        {"harvested_at": 2**63 - 1},
    ],
)
def test_invalid_update_body(client, harvest_store, body):
    created = client.post(URL, json=VALID_HARVEST).json()

    response = client.patch(
        f"{URL}/{created['id']}",
        json=body,
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"farm_id": 0},
        {"sort_by": "unknown"},
        {"sort_order": "invalid"},
        {"harvested_from": 500, "harvested_to": 100},
        {"harvested_from": -1},
        {"harvested_to": 2**63},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"unknown_filter": 1},
    ],
)
def test_invalid_query_parameters(client, harvest_store, params):
    response = client.get(URL, params=params)

    assert response.status_code == 422
