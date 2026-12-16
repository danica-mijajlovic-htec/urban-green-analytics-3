import pytest
from fastapi.testclient import TestClient

from api.tests.test_farm_endpoints import create_farm, error_fields

SENSOR = {"farm_id": 1, "sensor_type_id": 1, "serial_number": "TEMP-1"}


@pytest.fixture
def farms_ready(client: TestClient, farm_store):
    create_farm(client, name="Farm A")
    create_farm(client, name="Farm B")
    return farm_store


def create_sensor(client: TestClient, **overrides):
    return client.post("/v1/sensors", json={**SENSOR, **overrides})


def test_create_returns_201_with_location_and_type(client, farms_ready):
    response = create_sensor(client)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/sensors/1")
    body = response.json()
    assert body["farm_id"] == 1
    assert body["sensor_type"] == {"id": 1, "name": "Temperature", "unit": "°C"}
    assert body["serial_number"] == "TEMP-1"
    assert body["created_at"] == body["updated_at"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"serial_number": " "}, "body.serial_number"),
        ({"serial_number": "x" * 51}, "body.serial_number"),
        ({"farm_id": 0}, "body.farm_id"),
        ({"sensor_type_id": -1}, "body.sensor_type_id"),
        ({"sensor_type_id": 2**63}, "body.sensor_type_id"),
        ({"id": 3}, "body.id"),
    ],
)
def test_create_rejects_invalid_input(client, farms_ready, overrides, field):
    response = create_sensor(client, **overrides)

    assert response.status_code == 422
    assert field in error_fields(response)


def test_create_rejects_a_missing_body(client, farms_ready):
    response = client.post("/v1/sensors", json={})

    assert error_fields(response) == {
        "body.farm_id",
        "body.sensor_type_id",
        "body.serial_number",
    }


def test_create_with_unknown_farm_and_type_is_422(client, farms_ready):
    response = create_sensor(client, farm_id=99, sensor_type_id=99)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert error_fields(response) == {"body.farm_id", "body.sensor_type_id"}


def test_create_in_a_deleted_farm_is_422(client, farms_ready):
    client.delete("/v1/farms/1")

    response = create_sensor(client)

    assert response.status_code == 422
    assert error_fields(response) == {"body.farm_id"}


def test_create_with_a_taken_serial_is_409(client, farms_ready):
    create_sensor(client)

    response = create_sensor(client)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_get_returns_the_sensor(client, farms_ready):
    create_sensor(client)

    response = client.get("/v1/sensors/1")

    assert response.status_code == 200
    assert response.json()["serial_number"] == "TEMP-1"


def test_get_missing_sensor_is_404(client, farms_ready):
    response = client.get("/v1/sensors/42")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Sensor 42 does not exist."


@pytest.mark.parametrize("sensor_id", ["0", "abc"])
def test_get_with_an_invalid_id_is_422(client, farms_ready, sensor_id):
    assert client.get(f"/v1/sensors/{sensor_id}").status_code == 422


def test_list_filters_by_farm_and_type(client, farms_ready):
    create_sensor(client, serial_number="A-1", farm_id=1, sensor_type_id=1)
    create_sensor(client, serial_number="A-2", farm_id=1, sensor_type_id=2)
    create_sensor(client, serial_number="B-1", farm_id=2, sensor_type_id=1)

    def serials(**params):
        body = client.get("/v1/sensors", params=params).json()
        return [s["serial_number"] for s in body["items"]], body["total"]

    assert serials() == (["A-1", "A-2", "B-1"], 3)
    assert serials(farm_id=1) == (["A-1", "A-2"], 2)
    assert serials(sensor_type_id=1) == (["A-1", "B-1"], 2)
    assert serials(farm_id=1, sensor_type_id=2) == (["A-2"], 1)
    assert serials(limit=1, offset=2) == (["B-1"], 3)


def test_list_rejects_bad_filters(client, farms_ready):
    response = client.get("/v1/sensors", params={"farm_id": "x", "offset": -1})

    assert response.status_code == 422
    assert error_fields(response) == {"query.farm_id", "query.offset"}


def test_patch_changes_serial_and_type(client, farms_ready):
    create_sensor(client)

    response = client.patch(
        "/v1/sensors/1", json={"serial_number": "NEW-1", "sensor_type_id": 2}
    )

    assert response.status_code == 200
    assert response.json()["serial_number"] == "NEW-1"
    assert response.json()["sensor_type"]["name"] == "Humidity"
    assert response.json()["farm_id"] == 1


def test_the_farm_of_a_sensor_cannot_be_changed(client, farms_ready):
    create_sensor(client)

    response = client.patch("/v1/sensors/1", json={"farm_id": 2})

    assert response.status_code == 422
    assert "body.farm_id" in error_fields(response)
    assert client.get("/v1/sensors/1").json()["farm_id"] == 1


@pytest.mark.parametrize("body", [{}, {"serial_number": None}, {"created_at": 5}])
def test_patch_rejects_invalid_bodies(client, farms_ready, body):
    create_sensor(client)

    assert client.patch("/v1/sensors/1", json=body).status_code == 422


def test_patch_missing_sensor_is_404(client, farms_ready):
    response = client.patch("/v1/sensors/42", json={"serial_number": "X"})

    assert response.status_code == 404


def test_patch_to_a_taken_serial_is_409(client, farms_ready):
    create_sensor(client, serial_number="ONE")
    create_sensor(client, serial_number="TWO")

    response = client.patch("/v1/sensors/2", json={"serial_number": "ONE"})

    assert response.status_code == 409


def test_patch_to_an_unknown_type_is_422(client, farms_ready):
    create_sensor(client)

    response = client.patch("/v1/sensors/1", json={"sensor_type_id": 99})

    assert response.status_code == 422
    assert error_fields(response) == {"body.sensor_type_id"}


def test_delete_returns_204_and_hides_the_sensor(client, farms_ready):
    create_sensor(client)

    response = client.delete("/v1/sensors/1")

    assert response.status_code == 204
    assert client.get("/v1/sensors/1").status_code == 404
    assert client.get("/v1/sensors").json()["items"] == []
    assert farms_ready.sensors[1].is_deleted is True


def test_delete_missing_sensor_is_404(client, farms_ready):
    assert client.delete("/v1/sensors/42").status_code == 404


def test_the_serial_of_a_deleted_sensor_stays_reserved(client, farms_ready):
    create_sensor(client)
    client.delete("/v1/sensors/1")

    response = create_sensor(client)

    assert response.status_code == 409
