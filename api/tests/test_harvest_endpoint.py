import time
from decimal import Decimal

import pytest

NOW = int(time.time())
PAST = NOW - 3600
FUTURE = NOW + 3600
HARVEST = {
    "farm_id": 1,
    "crop_id": 2,
    "quality_grade_id": 1,
    "weight_kg": 302.6,
    "harvested_at": PAST,
}


def create_harvest(client, **overrides):
    return client.post("/v1/harvests", json={**HARVEST, **overrides})


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def test_create_returns_201_and_the_api_sets_the_creation_time(client, harvest_store):
    response = create_harvest(client)

    body = response.json()
    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/harvests/1")
    assert body["weight_kg"] == 302.6
    assert body["harvested_at"] == PAST
    assert body["created_at"] >= NOW
    assert body["created_at"] == body["updated_at"]
    assert "is_deleted" not in body


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"weight_kg": 0}, "body.weight_kg"),
        ({"weight_kg": -1}, "body.weight_kg"),
        ({"weight_kg": 1.234}, "body.weight_kg"),
        ({"weight_kg": 100000000}, "body.weight_kg"),
        ({"farm_id": 0}, "body.farm_id"),
        ({"harvested_at": -1}, "body.harvested_at"),
        ({"id": 7}, "body.id"),
        ({"created_at": 1}, "body.created_at"),
        ({"updated_at": 1}, "body.updated_at"),
        ({"is_deleted": True}, "body.is_deleted"),
    ],
)
def test_create_rejects_invalid_input_and_fields_a_client_may_not_set(
    client, harvest_store, overrides, field
):
    response = create_harvest(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert field in error_fields(response)
    assert harvest_store.harvests == {}


def test_create_accepts_the_largest_weight_the_column_holds(client, harvest_store):
    assert create_harvest(client, weight_kg=99999999.99).status_code == 201


def test_create_names_every_missing_field(client, harvest_store):
    response = client.post("/v1/harvests", json={})

    assert error_fields(response) == {f"body.{name}" for name in HARVEST}


def test_create_with_a_harvest_time_in_the_future_is_422(client, harvest_store):
    response = create_harvest(client, harvested_at=FUTURE)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {"body.harvested_at"}
    assert harvest_store.harvests == {}


def test_create_with_unknown_references_is_422(client, harvest_store):
    response = create_harvest(client, farm_id=99, crop_id=99, quality_grade_id=99)

    assert response.status_code == 422
    assert error_fields(response) == {
        "body.farm_id",
        "body.crop_id",
        "body.quality_grade_id",
    }
    assert harvest_store.harvests == {}


def test_get_returns_the_harvest(client, harvest_store):
    harvest_store.seed()

    response = client.get("/v1/harvests/1")

    assert response.status_code == 200
    assert response.json() == {
        "id": 1,
        "farm_id": 1,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 10.5,
        "harvested_at": 100,
        "created_at": 200,
        "updated_at": 200,
    }


def test_get_missing_harvest_is_404(client, harvest_store):
    response = client.get("/v1/harvests/42")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Harvest 42 does not exist."


@pytest.mark.parametrize("harvest_id", ["0", "-1", "abc"])
def test_get_with_an_invalid_id_is_422(client, harvest_store, harvest_id):
    response = client.get(f"/v1/harvests/{harvest_id}")

    assert response.status_code == 422
    assert "path.harvest_id" in error_fields(response)


def test_list_returns_a_page(client, harvest_store):
    harvest_store.seed()
    harvest_store.seed(weight_kg=Decimal("20"))

    body = client.get("/v1/harvests").json()

    assert body["total"] == 2
    assert [item["weight_kg"] for item in body["items"]] == [10.5, 20.0]
    assert (body["limit"], body["offset"]) == (50, 0)


def test_list_defaults_to_newest_harvest_first(client, harvest_store):
    client.get("/v1/harvests")

    assert harvest_store.list_calls == [
        {
            "limit": 50,
            "offset": 0,
            "farm_id": None,
            "crop_id": None,
            "quality_grade_id": None,
            "harvested_from": None,
            "harvested_to": None,
            "sort": "-harvested_at",
        }
    ]


def test_list_passes_every_filter_to_the_store(client, harvest_store):
    params = {
        "limit": 10,
        "offset": 20,
        "farm_id": 2,
        "crop_id": 3,
        "quality_grade_id": 1,
        "harvested_from": 100,
        "harvested_to": 200,
        "sort": "weight_kg",
    }

    client.get("/v1/harvests", params=params)

    assert harvest_store.list_calls == [params]


@pytest.mark.parametrize(
    "sort", ["harvested_at", "-harvested_at", "weight_kg", "-weight_kg"]
)
def test_list_accepts_every_sort(client, harvest_store, sort):
    client.get("/v1/harvests", params={"sort": sort})

    assert harvest_store.list_calls[0]["sort"] == sort


def test_list_accepts_a_time_range_of_a_single_second(client, harvest_store):
    response = client.get(
        "/v1/harvests", params={"harvested_from": 100, "harvested_to": 100}
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "id"},
        {"sort": "created_at"},
        {"farm_id": 0},
        {"harvested_from": -1},
        {"harvested_from": 200, "harvested_to": 100},
        {"limit": 500},
        {"unknown": 1},
    ],
)
def test_list_rejects_bad_parameters(client, harvest_store, params):
    response = client.get("/v1/harvests", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert harvest_store.list_calls == []


def test_patch_changes_only_the_fields_sent_and_refreshes_updated_at(
    client, harvest_store
):
    harvest_store.seed()

    response = client.patch("/v1/harvests/1", json={"weight_kg": 15.25})

    body = response.json()
    assert response.status_code == 200
    assert body["weight_kg"] == 15.25
    assert body["crop_id"] == 1
    assert body["harvested_at"] == 100
    assert body["created_at"] == 200
    assert body["updated_at"] >= NOW


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"weight_kg": None},
        {"weight_kg": 0},
        {"farm_id": 2},
        {"id": 5},
        {"created_at": 1},
        {"updated_at": 1},
        {"is_deleted": True},
    ],
)
def test_patch_rejects_invalid_bodies_and_fields_a_client_may_not_change(
    client, harvest_store, body
):
    harvest_store.seed()

    response = client.patch("/v1/harvests/1", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert harvest_store.harvests[1].farm_id == 1
    assert harvest_store.harvests[1].updated_at == 200


def test_patch_cannot_move_the_harvest_after_it_was_logged(client, harvest_store):
    harvest_store.seed(harvested_at=900, created_at=1000)

    late = client.patch("/v1/harvests/1", json={"harvested_at": 1001})
    on_time = client.patch("/v1/harvests/1", json={"harvested_at": 1000})

    assert late.status_code == 422
    assert error_fields(late) == {"body.harvested_at"}
    assert on_time.status_code == 200


def test_patch_with_an_unknown_crop_is_422(client, harvest_store):
    harvest_store.seed()

    response = client.patch("/v1/harvests/1", json={"crop_id": 99})

    assert response.status_code == 422
    assert error_fields(response) == {"body.crop_id"}
    assert harvest_store.harvests[1].updated_at == 200


def test_patch_missing_harvest_is_404(client, harvest_store):
    assert client.patch("/v1/harvests/42", json={"weight_kg": 1}).status_code == 404


def test_delete_returns_204_and_hides_the_harvest(client, harvest_store):
    harvest_store.seed()

    response = client.delete("/v1/harvests/1")

    assert response.status_code == 204
    assert response.content == b""
    assert harvest_store.harvests[1].is_deleted is True
    assert harvest_store.harvests[1].created_at == 200
    assert harvest_store.harvests[1].updated_at >= NOW
    assert client.get("/v1/harvests/1").status_code == 404
    assert client.get("/v1/harvests").json()["items"] == []


def test_delete_missing_harvest_is_404(client, harvest_store):
    assert client.delete("/v1/harvests/42").status_code == 404
