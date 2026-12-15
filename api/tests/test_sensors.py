from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.sensor import get_sensor_repository
from api.errors import ConflictError
from api.main import app

FARMS = {
    1: SimpleNamespace(id=1, name="Farm One"),
    2: SimpleNamespace(id=2, name="Farm Two"),
}
TYPE_IDS = {"Temperature": 1, "Humidity": 2}
TYPE_NAMES = {1: "Temperature", 2: "Humidity"}


def link(sensor: SimpleNamespace) -> SimpleNamespace:
    sensor.farm = FARMS[sensor.farm_id]
    sensor.sensor_type = SimpleNamespace(name=TYPE_NAMES[sensor.sensor_type_id])
    return sensor


def make_sensor(
    sensor_id: int, serial: str, farm_id: int, type_id: int
) -> SimpleNamespace:
    return link(
        SimpleNamespace(
            id=sensor_id,
            serial_number=serial,
            farm_id=farm_id,
            sensor_type_id=type_id,
            created_at=1000,
            updated_at=1000,
        )
    )


class FakeSensorRepository:
    def __init__(self) -> None:
        self.sensors = {
            1: make_sensor(1, "S-1", farm_id=1, type_id=1),
            2: make_sensor(2, "S-2", farm_id=1, type_id=2),
            3: make_sensor(3, "S-3", farm_id=2, type_id=1),
        }
        self.list_calls: list[tuple[int, int, int | None, int | None]] = []

    def list_sensors(self, limit, offset, farm_id, sensor_type_id):
        self.list_calls.append((limit, offset, farm_id, sensor_type_id))
        rows = [
            sensor
            for sensor in self.sensors.values()
            if (farm_id is None or sensor.farm_id == farm_id)
            and (sensor_type_id is None or sensor.sensor_type_id == sensor_type_id)
        ]
        return rows[offset : offset + limit], len(rows)

    def get_sensor(self, sensor_id: int):
        return self.sensors.get(sensor_id)

    def farm_exists(self, farm_id: int) -> bool:
        return farm_id in FARMS

    def find_sensor_type_id(self, name: str):
        return TYPE_IDS.get(name)

    def _check_serial(self, serial: str, sensor_id: int | None = None) -> None:
        for sensor in self.sensors.values():
            if sensor.serial_number == serial and sensor.id != sensor_id:
                raise ConflictError("A sensor with this serial number already exists.")

    def add_sensor(self, farm_id: int, sensor_type_id: int, serial_number: str):
        self._check_serial(serial_number)
        sensor = make_sensor(
            max(self.sensors) + 1, serial_number, farm_id, sensor_type_id
        )
        self.sensors[sensor.id] = sensor
        return sensor

    def update_sensor(self, sensor, changes):
        if "serial_number" in changes:
            self._check_serial(changes["serial_number"], sensor.id)
        for column, value in changes.items():
            setattr(sensor, column, value)
        sensor.updated_at = 2000
        return link(sensor)

    def delete_sensor(self, sensor) -> None:
        del self.sensors[sensor.id]


@pytest.fixture
def repository(client: TestClient) -> FakeSensorRepository:
    fake = FakeSensorRepository()
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake


SENSOR_ONE = {
    "id": 1,
    "serial_number": "S-1",
    "sensor_type": "Temperature",
    "farm": {"id": 1, "name": "Farm One"},
    "created_at": 1000,
    "updated_at": 1000,
}

NEW_SENSOR = {"farm_id": 2, "sensor_type": "Humidity", "serial_number": "S-4"}


# GET /sensors


def test_list_returns_a_page_of_sensors(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.get("/v1/sensors?limit=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [SENSOR_ONE],
        "total": 3,
        "limit": 1,
        "offset": 0,
    }


@pytest.mark.parametrize(
    ("query", "serials", "call"),
    [
        ("farm_id=1", ["S-1", "S-2"], (20, 0, 1, None)),
        ("sensor_type=Temperature", ["S-1", "S-3"], (20, 0, None, 1)),
        ("farm_id=1&sensor_type=Temperature", ["S-1"], (20, 0, 1, 1)),
    ],
)
def test_list_filters_by_farm_and_type(
    client: TestClient,
    repository: FakeSensorRepository,
    query: str,
    serials: list[str],
    call: tuple[int, int, int | None, int | None],
) -> None:
    response = client.get(f"/v1/sensors?{query}")

    assert response.status_code == 200
    assert [s["serial_number"] for s in response.json()["items"]] == serials
    assert repository.list_calls == [call]


@pytest.mark.parametrize("query", ["farm_id=99", "sensor_type=Wind"])
def test_list_rejects_unknown_filter_values(
    client: TestClient, repository: FakeSensorRepository, query: str
) -> None:
    response = client.get(f"/v1/sensors?{query}")

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


# GET /sensors/{id}


def test_get_returns_the_sensor(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.get("/v1/sensors/1")

    assert response.status_code == 200
    assert response.json() == SENSOR_ONE


def test_get_missing_sensor_is_404(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.get("/v1/sensors/99")

    assert response.status_code == 404
    assert response.json()["detail"] == "Sensor 99 does not exist."


# POST /sensors


def test_create_returns_the_new_sensor(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.post("/v1/sensors", json=NEW_SENSOR)

    assert response.status_code == 201
    assert response.json() == {
        "id": 4,
        "serial_number": "S-4",
        "sensor_type": "Humidity",
        "farm": {"id": 2, "name": "Farm Two"},
        "created_at": 1000,
        "updated_at": 1000,
    }


def test_create_with_taken_serial_is_409(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.post("/v1/sensors", json={**NEW_SENSOR, "serial_number": "S-1"})

    assert response.status_code == 409


@pytest.mark.parametrize(("field", "value"), [("farm_id", 99), ("sensor_type", "Wind")])
def test_create_with_unknown_reference_is_422(
    client: TestClient,
    repository: FakeSensorRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/sensors", json={**NEW_SENSOR, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"
    assert 4 not in repository.sensors


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("farm_id", 0),
        ("serial_number", "   "),
        ("serial_number", "x" * 51),
        ("sensor_type", ""),
    ],
)
def test_create_rejects_invalid_values(
    client: TestClient,
    repository: FakeSensorRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/sensors", json={**NEW_SENSOR, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"
    assert 4 not in repository.sensors


# PATCH /sensors/{id}


def test_update_changes_only_the_sent_fields(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"serial_number": "S-1B"})

    assert response.status_code == 200
    assert response.json() == {
        **SENSOR_ONE,
        "serial_number": "S-1B",
        "updated_at": 2000,
    }


def test_update_can_change_the_type(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"sensor_type": "Humidity"})

    assert response.status_code == 200
    assert response.json()["sensor_type"] == "Humidity"
    assert repository.sensors[1].sensor_type_id == 2


def test_update_cannot_move_the_sensor_to_another_farm(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"farm_id": 2})

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "body.farm_id"
    assert repository.sensors[1].farm_id == 1


def test_update_missing_sensor_is_404(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/99", json={"serial_number": "S-9"})

    assert response.status_code == 404


def test_update_to_taken_serial_is_409(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"serial_number": "S-2"})

    assert response.status_code == 409


def test_update_with_unknown_type_is_422(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"sensor_type": "Wind"})

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


def test_update_rejects_null(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.patch("/v1/sensors/1", json={"serial_number": None})

    assert response.status_code == 422
    assert repository.sensors[1].serial_number == "S-1"


# DELETE /sensors/{id}


def test_delete_removes_the_sensor(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.delete("/v1/sensors/1")

    assert response.status_code == 204
    assert client.get("/v1/sensors/1").status_code == 404


def test_delete_missing_sensor_is_404(
    client: TestClient, repository: FakeSensorRepository
) -> None:
    response = client.delete("/v1/sensors/99")

    assert response.status_code == 404
