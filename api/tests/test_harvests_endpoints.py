import pytest
from fastapi.testclient import TestClient

from api.data_access.harvests import get_harvest_repository
from api.main import app
from api.tests.fake_harvest_store import FakeHarvestStore

PAST = 1_700_000_000


@pytest.fixture
def store(client: TestClient) -> FakeHarvestStore:
    fake = FakeHarvestStore()
    app.dependency_overrides[get_harvest_repository] = lambda: fake
    return fake


def create_harvest(client: TestClient, **overrides):
    body = {
        "farm_id": 35,
        "crop_id": 3,
        "quality_grade_id": 1,
        "weight_kg": 302.6,
        "harvested_at": PAST,
    }
    body.update(overrides)
    return client.post("/v1/harvests", json=body)


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def test_create_returns_201_with_location_and_references(client, store):
    response = create_harvest(client)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/harvests/1")
    body = response.json()
    assert body["farm"] == {"id": 35, "name": "UG Farm 035", "is_deleted": False}
    assert body["crop"] == {"id": 3, "name": "Basil", "is_deleted": False}
    assert body["quality_grade"] == {
        "id": 1,
        "name": "Grade A - Premium",
        "is_deleted": False,
    }
    assert body["weight_kg"] == 302.6
    assert body["harvested_at"] == PAST
    assert body["created_at"] == body["updated_at"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"weight_kg": 0}, "body.weight_kg"),
        ({"weight_kg": -5}, "body.weight_kg"),
        ({"weight_kg": 1.234}, "body.weight_kg"),
        ({"weight_kg": 123456789.5}, "body.weight_kg"),
        ({"farm_id": 0}, "body.farm_id"),
        ({"crop_id": 2**63}, "body.crop_id"),
        ({"harvested_at": -1}, "body.harvested_at"),
        ({"harvested_at": 2**63}, "body.harvested_at"),
        ({"created_at": PAST}, "body.created_at"),
        ({"quality_grade": "Grade A"}, "body.quality_grade"),
    ],
)
def test_create_rejects_invalid_input(client, store, overrides, field):
    response = create_harvest(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert field in error_fields(response)


def test_create_rejects_missing_fields(client, store):
    response = client.post("/v1/harvests", json={})

    assert response.status_code == 422
    assert error_fields(response) == {
        "body.farm_id",
        "body.crop_id",
        "body.quality_grade_id",
        "body.weight_kg",
        "body.harvested_at",
    }


def test_create_in_the_future_is_422(client, store):
    response = create_harvest(client, harvested_at=2**40)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {"body.harvested_at"}
    assert store.harvests == {}


@pytest.mark.parametrize("field", ["farm_id", "crop_id", "quality_grade_id"])
def test_create_with_unknown_reference_is_422(client, store, field):
    response = create_harvest(client, **{field: 99})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {f"body.{field}"}


def test_get_returns_the_harvest(client, store):
    create_harvest(client)

    response = client.get("/v1/harvests/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1


def test_get_unknown_is_404(client, store):
    response = client.get("/v1/harvests/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_get_with_invalid_id_is_422(client, store):
    response = client.get("/v1/harvests/0")

    assert response.status_code == 422


def test_patch_changes_only_what_was_sent(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={"weight_kg": 310.5})

    assert response.status_code == 200
    body = response.json()
    assert body["weight_kg"] == 310.5
    assert body["quality_grade"]["id"] == 1
    assert body["harvested_at"] == PAST


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"farm_id": 36}, "body.farm_id"),
        ({"crop_id": 4}, "body.crop_id"),
    ],
)
def test_patch_rejects_invalid_input(client, store, body, field):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json=body)

    assert response.status_code == 422
    assert field in error_fields(response)


def test_patch_with_null_is_422(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={"weight_kg": None})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_patch_with_empty_body_is_422(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={})

    assert response.status_code == 422


def test_patch_may_not_move_harvest_after_logging(client, store):
    created_at = create_harvest(client).json()["created_at"]

    response = client.patch("/v1/harvests/1", json={"harvested_at": created_at + 1})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {"body.harvested_at"}


def test_patch_unknown_is_404(client, store):
    response = client.patch("/v1/harvests/999", json={"weight_kg": 1})

    assert response.status_code == 404


def test_delete_returns_204_and_hides_the_harvest(client, store):
    create_harvest(client)

    response = client.delete("/v1/harvests/1")

    assert response.status_code == 204
    assert client.get("/v1/harvests/1").status_code == 404


def test_delete_unknown_is_404(client, store):
    response = client.delete("/v1/harvests/999")

    assert response.status_code == 404


def test_list_filters_sorts_and_pages(client, store):
    for weight in (10, 30, 20):
        create_harvest(client, weight_kg=weight)
    create_harvest(client, farm_id=36, weight_kg=99)

    response = client.get(
        "/v1/harvests",
        params={"farm_id": 35, "sort": "-weight_kg", "limit": 2},
    )

    assert response.status_code == 200
    body = response.json()
    assert [h["weight_kg"] for h in body["items"]] == [30, 20]
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 0


def test_list_default_is_newest_harvest_first(client, store):
    create_harvest(client, harvested_at=PAST)
    create_harvest(client, harvested_at=PAST + 100)

    response = client.get("/v1/harvests")

    times = [h["harvested_at"] for h in response.json()["items"]]
    assert times == [PAST + 100, PAST]


def test_list_time_range_is_inclusive(client, store):
    for offset in (0, 100, 200):
        create_harvest(client, harvested_at=PAST + offset)

    response = client.get(
        "/v1/harvests",
        params={"harvested_from": PAST + 100, "harvested_to": PAST + 200},
    )

    assert response.json()["total"] == 2


@pytest.mark.parametrize(
    "params",
    [
        {"harvested_from": 20, "harvested_to": 10},
        {"sort": "id"},
        {"farmid": 35},
        {"limit": 101},
    ],
)
def test_list_rejects_invalid_query(client, store, params):
    response = client.get("/v1/harvests", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
