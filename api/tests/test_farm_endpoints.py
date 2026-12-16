import pytest
from fastapi.testclient import TestClient

from api.tests.fake_farm_store import FakeFarmSensorStore

FARM = {
    "name": "Farm A",
    "street_address": "Main street 1",
    "city_id": 1,
    "latitude": 52.5,
    "longitude": 13.3,
    "infrastructure_type_id": 1,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 1000,
    "growing_beds": 100,
}


def create_farm(client: TestClient, **overrides):
    return client.post("/v1/farms", json={**FARM, **overrides})


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def test_create_returns_201_with_location_header_and_client_shape(
    client, farm_store: FakeFarmSensorStore
):
    response = create_farm(client)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/farms/1")
    body = response.json()
    assert body["location"] == {
        "street_address": "Main street 1",
        "city": {
            "id": 1,
            "name": "Berlin",
            "region": "Berlin",
            "country": "Germany",
        },
        "latitude": 52.5,
        "longitude": 13.3,
    }
    assert body["infrastructure_type"] == {"id": 1, "name": "Hydroponic Facility"}
    assert body["growing_system_type"] == {"id": 1, "name": "Vertical Farming"}
    assert "city_id" not in body
    assert body["created_at"] == body["updated_at"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"name": "  "}, "body.name"),
        ({"name": "x" * 101}, "body.name"),
        ({"street_address": ""}, "body.street_address"),
        ({"latitude": 90.5}, "body.latitude"),
        ({"longitude": -180.5}, "body.longitude"),
        ({"floor_area_sq_m": 0}, "body.floor_area_sq_m"),
        ({"floor_area_sq_m": 2**31}, "body.floor_area_sq_m"),
        ({"growing_beds": -1}, "body.growing_beds"),
        ({"city_id": 0}, "body.city_id"),
        ({"id": 7}, "body.id"),
    ],
)
def test_create_rejects_invalid_input(client, farm_store, overrides, field):
    response = create_farm(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert field in error_fields(response)


def test_create_rejects_a_missing_body(client, farm_store):
    response = client.post("/v1/farms", json={})

    assert response.status_code == 422
    assert len(error_fields(response)) == len(FARM)


def test_create_with_unknown_references_is_422(client, farm_store):
    response = create_farm(client, city_id=99, growing_system_type_id=99)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {"body.city_id", "body.growing_system_type_id"}


def test_create_with_a_taken_name_is_409(client, farm_store):
    create_farm(client)

    response = create_farm(client)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_get_returns_the_farm(client, farm_store):
    create_farm(client)

    response = client.get("/v1/farms/1")

    assert response.status_code == 200
    assert response.json()["name"] == "Farm A"


def test_get_missing_farm_is_404(client, farm_store):
    response = client.get("/v1/farms/42")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Farm 42 does not exist."


@pytest.mark.parametrize("farm_id", ["0", "-1", "abc"])
def test_get_with_an_invalid_id_is_422(client, farm_store, farm_id):
    response = client.get(f"/v1/farms/{farm_id}")

    assert response.status_code == 422
    assert "path.farm_id" in error_fields(response)


def test_list_paginates_and_filters(client, farm_store):
    create_farm(client, name="Alpha Farm")
    create_farm(client, name="Beta Farm", city_id=2)
    create_farm(client, name="Gamma", infrastructure_type_id=2)
    create_farm(client, name="Delta", growing_system_type_id=2)

    def names(**params):
        body = client.get("/v1/farms", params=params).json()
        return [farm["name"] for farm in body["items"]], body["total"]

    assert names() == (["Alpha Farm", "Beta Farm", "Gamma", "Delta"], 4)
    assert names(city_id=2) == (["Beta Farm"], 1)
    assert names(infrastructure_type_id=2) == (["Gamma"], 1)
    assert names(growing_system_type_id=2) == (["Delta"], 1)
    assert names(name="FARM") == (["Alpha Farm", "Beta Farm"], 2)
    assert names(limit=2, offset=1) == (["Beta Farm", "Gamma"], 4)
    assert names(city_id=1, name="farm") == (["Alpha Farm"], 1)


def test_list_rejects_bad_filters(client, farm_store):
    response = client.get("/v1/farms", params={"city_id": 0, "limit": 500})

    assert response.status_code == 422
    assert error_fields(response) == {"query.city_id", "query.limit"}


def test_patch_changes_only_the_fields_sent(client, farm_store):
    create_farm(client)

    response = client.patch("/v1/farms/1", json={"growing_beds": 150})

    assert response.status_code == 200
    assert response.json()["growing_beds"] == 150
    assert response.json()["name"] == "Farm A"


def test_patch_to_another_city_changes_the_location(client, farm_store):
    create_farm(client)

    response = client.patch("/v1/farms/1", json={"city_id": 2})

    assert response.json()["location"]["city"]["name"] == "Belgrade"


@pytest.mark.parametrize(
    "body",
    [{}, {"name": None}, {"created_at": 1}, {"latitude": 100}, {"growing_beds": 0}],
)
def test_patch_rejects_invalid_bodies(client, farm_store, body):
    create_farm(client)

    response = client.patch("/v1/farms/1", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_patch_missing_farm_is_404(client, farm_store):
    assert client.patch("/v1/farms/42", json={"name": "X"}).status_code == 404


def test_patch_to_a_taken_name_is_409(client, farm_store):
    create_farm(client, name="One")
    create_farm(client, name="Two")

    response = client.patch("/v1/farms/2", json={"name": "One"})

    assert response.status_code == 409


def test_patch_to_an_unknown_city_is_422(client, farm_store):
    create_farm(client)

    response = client.patch("/v1/farms/1", json={"city_id": 99})

    assert response.status_code == 422
    assert error_fields(response) == {"body.city_id"}


def test_delete_returns_204_and_hides_the_farm(client, farm_store):
    create_farm(client)

    response = client.delete("/v1/farms/1")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/v1/farms/1").status_code == 404
    assert client.get("/v1/farms").json()["items"] == []
    assert farm_store.farms[1].is_deleted is True


def test_delete_missing_farm_is_404(client, farm_store):
    assert client.delete("/v1/farms/42").status_code == 404


def test_delete_hides_the_farms_sensors_and_keeps_other_sensors(client, farm_store):
    create_farm(client, name="Doomed")
    create_farm(client, name="Safe")
    for farm_id, serial in [(1, "D-1"), (1, "D-2"), (2, "S-1")]:
        client.post(
            "/v1/sensors",
            json={"farm_id": farm_id, "sensor_type_id": 1, "serial_number": serial},
        )

    client.delete("/v1/farms/1")

    assert client.get("/v1/sensors/1").status_code == 404
    assert client.get("/v1/sensors/2").status_code == 404
    assert client.get("/v1/sensors/3").status_code == 200
    remaining = client.get("/v1/sensors").json()
    assert remaining["total"] == 1
    assert [s["serial_number"] for s in remaining["items"]] == ["S-1"]
    assert farm_store.sensors[1].is_deleted is True
    assert farm_store.sensors[2].is_deleted is True
