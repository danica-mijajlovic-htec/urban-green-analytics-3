import time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from api.data_access.harvests import get_harvest_repository
from api.main import app
from api.tests.fake_harvest_store import FakeHarvestStore

NEW_HARVEST = {
    "farm_id": 1,
    "crop_id": 1,
    "quality_grade_id": 1,
    "weight_kg": 302.6,
    "harvested_at": 1_700_000_000,
}


@pytest.fixture
def harvest_store(client: TestClient) -> FakeHarvestStore:
    fake = FakeHarvestStore()
    app.dependency_overrides[get_harvest_repository] = lambda: fake
    return fake


def ids(response) -> list[int]:
    return [harvest["id"] for harvest in response.json()["items"]]


# ---------- List ----------


def test_list_returns_a_page_newest_harvest_first(client, harvest_store):
    old = harvest_store.put(harvested_at=100)
    new = harvest_store.put(harvested_at=300)
    middle = harvest_store.put(harvested_at=200)

    response = client.get("/v1/harvests")

    assert response.status_code == 200
    assert ids(response) == [new.id, middle.id, old.id]
    body = response.json()
    assert body["total"] == 3
    assert body["limit"] == 50
    assert body["offset"] == 0


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("farm_id=2", [2]),
        ("crop_id=2", [3]),
        ("quality_grade_id=2", [4]),
        ("harvested_from=200", [1, 2, 3, 4]),
        ("harvested_to=200", [1]),
        ("harvested_from=200&harvested_to=200", [1]),
    ],
)
def test_list_filters(client, harvest_store, query, expected):
    harvest_store.put(harvested_at=200)
    harvest_store.put(farm_id=2, harvested_at=300)
    harvest_store.put(crop_id=2, harvested_at=300)
    harvest_store.put(quality_grade_id=2, harvested_at=300)

    response = client.get(f"/v1/harvests?{query}&sort=harvested_at")

    assert sorted(ids(response)) == expected


def test_list_filters_on_harvest_time_not_on_log_time(client, harvest_store):
    late_log = harvest_store.put(harvested_at=100, created_at=900)

    response = client.get("/v1/harvests?harvested_from=50&harvested_to=150")

    assert ids(response) == [late_log.id]


@pytest.mark.parametrize(
    ("sort", "expected"),
    [("weight_kg", [2, 3, 1]), ("-weight_kg", [1, 3, 2])],
)
def test_list_sorts_by_weight(client, harvest_store, sort, expected):
    harvest_store.put(weight_kg=Decimal("30"))
    harvest_store.put(weight_kg=Decimal("10"))
    harvest_store.put(weight_kg=Decimal("20"))

    response = client.get(f"/v1/harvests?sort={sort}")

    assert ids(response) == expected


def test_list_is_paginated(client, harvest_store):
    for _ in range(3):
        harvest_store.put()

    response = client.get("/v1/harvests?limit=1&offset=1&sort=created_at")

    assert len(response.json()["items"]) == 1
    assert response.json()["total"] == 3


@pytest.mark.parametrize(
    "query",
    [
        "sort=farm_id",
        "harvested_from=20&harvested_to=10",
        "harvested_from=-1",
        "limit=101",
        "farm_id=0",
    ],
)
def test_list_rejects_invalid_queries(client, harvest_store, query):
    response = client.get(f"/v1/harvests?{query}")

    assert response.status_code == 422


def test_list_leaves_out_deleted_harvests(client, harvest_store):
    kept = harvest_store.put()
    harvest_store.put(is_deleted=True)

    response = client.get("/v1/harvests")

    assert ids(response) == [kept.id]
    assert response.json()["total"] == 1


def test_harvests_of_a_deleted_farm_stay_listed(client, harvest_store):
    harvest = harvest_store.put(farm_id=3)

    response = client.get("/v1/harvests")

    assert ids(response) == [harvest.id]
    assert response.json()["items"][0]["farm"]["deleted"] is True


# ---------- Get ----------


def test_get_returns_the_api_shape(client, harvest_store):
    harvest = harvest_store.put(weight_kg=Decimal("12.50"))

    response = client.get(f"/v1/harvests/{harvest.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["farm"] == {"id": 1, "name": "UG Farm 001", "deleted": False}
    assert body["weight_kg"] == 12.5
    assert body["harvested_at"] == 1000
    assert body["created_at"] == 2000
    assert "farm_id" not in body
    assert "is_deleted" not in body


def test_get_missing_or_deleted_harvest_returns_404(client, harvest_store):
    deleted = harvest_store.put(is_deleted=True)

    assert client.get("/v1/harvests/999").status_code == 404
    assert client.get(f"/v1/harvests/{deleted.id}").status_code == 404


# ---------- Create ----------


def test_create_returns_201_and_sets_times_itself(client, harvest_store):
    before = int(time.time())

    response = client.post("/v1/harvests", json=NEW_HARVEST)

    assert response.status_code == 201
    body = response.json()
    assert body["harvested_at"] == NEW_HARVEST["harvested_at"]
    assert body["created_at"] >= before
    assert body["updated_at"] == body["created_at"]
    assert response.headers["location"].endswith(f"/v1/harvests/{body['id']}")


@pytest.mark.parametrize(
    "extra",
    [{"created_at": 0}, {"updated_at": 0}, {"id": 5}, {"is_deleted": True}],
)
def test_create_rejects_fields_only_the_api_sets(client, harvest_store, extra):
    response = client.post("/v1/harvests", json={**NEW_HARVEST, **extra})

    assert response.status_code == 422
    assert harvest_store.harvests == {}


def test_create_rejects_a_harvest_in_the_future(client, harvest_store):
    future = int(time.time()) + 3600

    response = client.post("/v1/harvests", json={**NEW_HARVEST, "harvested_at": future})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.harvested_at"
    assert harvest_store.harvests == {}


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"farm_id": 999}, "body.farm_id"),
        ({"farm_id": 3}, "body.farm_id"),
        ({"crop_id": 999}, "body.crop_id"),
        ({"quality_grade_id": 999}, "body.quality_grade_id"),
    ],
)
def test_create_rejects_missing_or_deleted_references(
    client, harvest_store, change, field
):
    response = client.post("/v1/harvests", json={**NEW_HARVEST, **change})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field
    assert harvest_store.harvests == {}


@pytest.mark.parametrize(
    "change",
    [{"weight_kg": 0}, {"weight_kg": 1.234}, {"harvested_at": -1}, {"farm_id": 0}],
)
def test_create_rejects_invalid_values(client, harvest_store, change):
    response = client.post("/v1/harvests", json={**NEW_HARVEST, **change})

    assert response.status_code == 422


# ---------- Update ----------


def test_update_changes_only_the_fields_sent(client, harvest_store):
    harvest = harvest_store.put(weight_kg=Decimal("10.00"), created_at=2000)

    response = client.patch(f"/v1/harvests/{harvest.id}", json={"weight_kg": 15})

    assert response.status_code == 200
    body = response.json()
    assert body["weight_kg"] == 15
    assert body["harvested_at"] == 1000
    assert body["created_at"] == 2000
    assert body["updated_at"] > 2000


@pytest.mark.parametrize(
    "body",
    [
        {"created_at": 0},
        {"updated_at": 0},
        {"harvested_at": 2001},
        {"weight_kg": None},
        {},
    ],
)
def test_update_rejects_invalid_changes(client, harvest_store, body):
    harvest = harvest_store.put(created_at=2000)

    response = client.patch(f"/v1/harvests/{harvest.id}", json=body)

    assert response.status_code == 422
    assert harvest_store.harvests[harvest.id].created_at == 2000


def test_update_missing_harvest_returns_404(client, harvest_store):
    response = client.patch("/v1/harvests/999", json={"weight_kg": 15})

    assert response.status_code == 404


# ---------- Delete ----------


def test_delete_marks_the_harvest_deleted(client, harvest_store):
    harvest = harvest_store.put()

    response = client.delete(f"/v1/harvests/{harvest.id}")

    assert response.status_code == 204
    assert harvest_store.harvests[harvest.id].is_deleted is True
    assert client.get(f"/v1/harvests/{harvest.id}").status_code == 404
    assert ids(client.get("/v1/harvests")) == []


def test_delete_missing_or_already_deleted_harvest_returns_404(client, harvest_store):
    harvest = harvest_store.put()
    client.delete(f"/v1/harvests/{harvest.id}")

    assert client.delete(f"/v1/harvests/{harvest.id}").status_code == 404
    assert client.delete("/v1/harvests/999").status_code == 404
