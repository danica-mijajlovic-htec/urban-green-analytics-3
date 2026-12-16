import time

import pytest

from api.data_access.harvests import get_harvest_repository
from api.main import app
from api.tests.fake_harvest_store import FakeHarvestStore

PAST = 1_700_000_000


@pytest.fixture
def store(client) -> FakeHarvestStore:
    fake = FakeHarvestStore()
    app.dependency_overrides[get_harvest_repository] = lambda: fake
    return fake


def create_harvest(client, **overrides):
    body = {
        "farm_id": 1,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 12.5,
        "harvested_at": PAST,
    }
    body.update(overrides)
    return client.post("/v1/harvests", json=body)


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def test_create_returns_201_with_location_and_refs(client, store):
    before = int(time.time())

    response = create_harvest(client)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/harvests/1")
    body = response.json()
    assert body["crop"] == {"id": 1, "name": "Basil"}
    assert body["quality_grade"] == {"id": 1, "name": "A"}
    assert body["weight_kg"] == 12.5
    assert body["harvested_at"] == PAST
    assert body["created_at"] >= before
    assert body["created_at"] == body["updated_at"]


def test_the_two_times_are_kept_apart(client, store):
    body = create_harvest(client, harvested_at=PAST).json()

    assert body["harvested_at"] == PAST
    assert body["created_at"] != body["harvested_at"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"created_at": 1}, "body.created_at"),
        ({"updated_at": 1}, "body.updated_at"),
        ({"is_deleted": True}, "body.is_deleted"),
        ({"id": 5}, "body.id"),
        ({"weight_kg": 0}, "body.weight_kg"),
        ({"weight_kg": -1}, "body.weight_kg"),
        ({"weight_kg": 1.234}, "body.weight_kg"),
        ({"weight_kg": 10**9}, "body.weight_kg"),
        ({"harvested_at": -1}, "body.harvested_at"),
        ({"harvested_at": "2026-01-01T00:00:00Z"}, "body.harvested_at"),
        ({"farm_id": 0}, "body.farm_id"),
        ({"crop_id": 2**63}, "body.crop_id"),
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


def test_create_rejects_a_future_harvest_time(client, store):
    response = create_harvest(client, harvested_at=int(time.time()) + 3600)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert "body.harvested_at" in error_fields(response)
    assert store.harvests == {}


@pytest.mark.parametrize(
    "overrides", [{"farm_id": 99}, {"crop_id": 99}, {"quality_grade_id": 99}]
)
def test_create_with_unknown_reference_is_422(client, store, overrides):
    response = create_harvest(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_get_returns_the_harvest(client, store):
    create_harvest(client)

    response = client.get("/v1/harvests/1")

    assert response.status_code == 200
    assert response.json()["id"] == 1


def test_get_missing_harvest_is_404(client, store):
    response = client.get("/v1/harvests/42")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Harvest 42 does not exist."


@pytest.mark.parametrize("harvest_id", ["0", "-1", "abc"])
def test_get_with_invalid_id_is_422(client, store, harvest_id):
    response = client.get(f"/v1/harvests/{harvest_id}")

    assert response.status_code == 422
    assert "path.harvest_id" in error_fields(response)


def seed_list(client):
    create_harvest(
        client,
        farm_id=1,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=10,
        harvested_at=1000,
    )
    create_harvest(
        client,
        farm_id=1,
        crop_id=2,
        quality_grade_id=2,
        weight_kg=30,
        harvested_at=2000,
    )
    create_harvest(
        client,
        farm_id=2,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=20,
        harvested_at=3000,
    )


def ids(response) -> list[int]:
    return [item["id"] for item in response.json()["items"]]


def test_list_defaults_to_newest_harvest_first(client, store):
    seed_list(client)

    response = client.get("/v1/harvests")

    assert ids(response) == [3, 2, 1]
    assert response.json()["total"] == 3


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"farm_id": 1}, [2, 1]),
        ({"crop_id": 1}, [3, 1]),
        ({"quality_grade_id": 2}, [2]),
        ({"farm_id": 1, "crop_id": 1}, [1]),
        ({"harvested_from": 2000}, [3, 2]),
        ({"harvested_to": 2000}, [2, 1]),
        ({"harvested_from": 1500, "harvested_to": 2500}, [2]),
        ({"harvested_from": 2000, "harvested_to": 2000}, [2]),
        ({"farm_id": 9}, []),
    ],
)
def test_list_filters(client, store, params, expected):
    seed_list(client)

    response = client.get("/v1/harvests", params=params)

    assert ids(response) == expected
    assert response.json()["total"] == len(expected)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"sort_by": "harvested_at", "order": "asc"}, [1, 2, 3]),
        ({"sort_by": "weight_kg", "order": "desc"}, [2, 3, 1]),
        ({"sort_by": "weight_kg", "order": "asc"}, [1, 3, 2]),
        ({"sort_by": "created_at", "order": "asc"}, [1, 2, 3]),
    ],
)
def test_list_sorts(client, store, params, expected):
    seed_list(client)

    assert ids(client.get("/v1/harvests", params=params)) == expected


def test_list_paginates(client, store):
    seed_list(client)

    page = client.get("/v1/harvests", params={"limit": 1, "offset": 1}).json()

    assert [h["id"] for h in page["items"]] == [2]
    assert page["total"] == 3
    assert page["limit"] == 1
    assert page["offset"] == 1


def test_list_rejects_bad_parameters(client, store):
    response = client.get(
        "/v1/harvests",
        params={"farm_id": 0, "limit": 500, "sort_by": "id", "order": "up"},
    )

    assert response.status_code == 422
    assert error_fields(response) == {
        "query.farm_id",
        "query.limit",
        "query.sort_by",
        "query.order",
    }


def test_list_rejects_an_inverted_time_range(client, store):
    response = client.get(
        "/v1/harvests", params={"harvested_from": 5, "harvested_to": 1}
    )

    assert response.status_code == 422


def test_patch_changes_only_the_fields_sent(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={"weight_kg": 14})

    assert response.status_code == 200
    assert response.json()["weight_kg"] == 14
    assert response.json()["quality_grade"]["name"] == "A"
    assert response.json()["harvested_at"] == PAST


def test_patch_can_correct_the_harvest_time(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={"harvested_at": PAST - 100})

    assert response.status_code == 200
    assert response.json()["harvested_at"] == PAST - 100
    assert response.json()["created_at"] != PAST - 100


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"weight_kg": None},
        {"weight_kg": 0},
        {"farm_id": 2},
        {"crop_id": 2},
        {"created_at": 1},
        {"updated_at": 1},
        {"is_deleted": True},
        {"id": 7},
    ],
)
def test_patch_rejects_invalid_bodies(client, store, body):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_patch_rejects_a_future_harvest_time(client, store):
    create_harvest(client)

    response = client.patch(
        "/v1/harvests/1", json={"harvested_at": int(time.time()) + 3600}
    )

    assert response.status_code == 422
    assert "body.harvested_at" in error_fields(response)


def test_patch_to_an_unknown_grade_is_422(client, store):
    create_harvest(client)

    response = client.patch("/v1/harvests/1", json={"quality_grade_id": 99})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_patch_missing_harvest_is_404(client, store):
    assert client.patch("/v1/harvests/42", json={"weight_kg": 1}).status_code == 404


def test_delete_returns_204_and_hides_the_harvest(client, store):
    seed_list(client)

    response = client.delete("/v1/harvests/2")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/v1/harvests/2").status_code == 404
    assert ids(client.get("/v1/harvests")) == [3, 1]
    assert client.get("/v1/harvests").json()["total"] == 2
    assert ids(client.get("/v1/harvests", params={"crop_id": 2})) == []
    assert client.patch("/v1/harvests/2", json={"weight_kg": 1}).status_code == 404
    assert store.harvests[2].is_deleted is True


def test_delete_missing_harvest_is_404(client, store):
    assert client.delete("/v1/harvests/42").status_code == 404
