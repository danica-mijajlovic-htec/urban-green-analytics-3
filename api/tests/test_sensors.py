import pytest
from fastapi.testclient import TestClient

from api.data_access.sensors import get_sensor_repository
from api.main import app
from api.models import Farm, Sensor, SensorType

FARM_1 = Farm(id=1, name="UG Farm 001")
FARM_2 = Farm(id=2, name="UG Farm 002")
TEMPERATURE = SensorType(id=1, name="Temperature", description="-", unit="°C")
HUMIDITY = SensorType(id=2, name="Humidity", description="-", unit="%")

NEW_SENSOR = {"farm_id": 1, "sensor_type_id": 1, "serial_number": "SN-NEW"}


def make_sensor(
    sensor_id: int, farm: Farm, sensor_type: SensorType = TEMPERATURE
) -> Sensor:
    return Sensor(
        id=sensor_id,
        farm_id=farm.id,
        sensor_type_id=sensor_type.id,
        serial_number=f"SN-{sensor_id}",
        created_at=1797249600,
        updated_at=1797249600,
        is_deleted=False,
        farm=farm,
        sensor_type=sensor_type,
    )


class FakeSensorStore:
    def __init__(self):
        self.sensors: dict[int, Sensor] = {}
        self.farms = {FARM_1.id: FARM_1, FARM_2.id: FARM_2}
        self.deleted_farm_ids: set[int] = set()
        self.types = {TEMPERATURE.id: TEMPERATURE, HUMIDITY.id: HUMIDITY}
        self.commits = 0

    def put(self, sensor: Sensor) -> None:
        self.sensors[sensor.id] = sensor

    def list(self, filters, page):
        sensors = [s for s in self.sensors.values() if not s.is_deleted]
        if filters.farm_id is not None:
            sensors = [s for s in sensors if s.farm_id == filters.farm_id]
        if filters.sensor_type_id is not None:
            sensors = [s for s in sensors if s.sensor_type_id == filters.sensor_type_id]
        if filters.serial_number:
            wanted = filters.serial_number.lower()
            sensors = [s for s in sensors if wanted in s.serial_number.lower()]
        return sensors[page.offset : page.offset + page.limit], len(sensors)

    def get(self, sensor_id):
        sensor = self.sensors.get(sensor_id)
        return sensor if sensor is not None and not sensor.is_deleted else None

    def serial_taken(self, serial, exclude_id=None):
        return any(
            s.serial_number == serial and s.id != exclude_id
            for s in self.sensors.values()
        )

    def reference_exists(self, kind, ref_id):
        if kind == "farm":
            # Like the database: deleted farms are hidden.
            return ref_id in self.farms and ref_id not in self.deleted_farm_ids
        if kind == "sensor_type":
            return ref_id in self.types
        return False

    def create(self, values):
        sensor = Sensor(**values)
        sensor.id = max(self.sensors, default=0) + 1
        sensor.is_deleted = False
        sensor.created_at = sensor.updated_at = 1797249600
        self.put(sensor)
        return sensor.id

    def update(self, sensor_id, changes):
        for field, value in changes.items():
            setattr(self.sensors[sensor_id], field, value)

    def mark_deleted(self, sensor_id):
        self.sensors[sensor_id].is_deleted = True

    def commit(self):
        for sensor in self.sensors.values():
            sensor.farm = self.farms[sensor.farm_id]
            sensor.sensor_type = self.types[sensor.sensor_type_id]
        self.commits += 1


@pytest.fixture
def store(client: TestClient) -> FakeSensorStore:
    fake = FakeSensorStore()
    fake.put(make_sensor(1, FARM_1))
    fake.put(make_sensor(2, FARM_1, HUMIDITY))
    fake.put(make_sensor(3, FARM_2))
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake


# ---------- List ----------


def test_list_sensors_returns_a_page(client, store):
    body = client.get("/v1/sensors").json()

    assert [s["id"] for s in body["items"]] == [1, 2, 3]
    assert body["total"] == 3


def test_list_sensors_filters_by_farm(client, store):
    body = client.get("/v1/sensors?farm_id=1").json()

    assert [s["id"] for s in body["items"]] == [1, 2]


def test_list_sensors_filters_by_type(client, store):
    body = client.get("/v1/sensors?sensor_type_id=2").json()

    assert [s["id"] for s in body["items"]] == [2]


def test_list_sensors_filters_by_farm_and_type(client, store):
    body = client.get("/v1/sensors?farm_id=1&sensor_type_id=1").json()

    assert [s["id"] for s in body["items"]] == [1]


def test_list_sensors_filters_by_part_of_the_serial(client, store):
    body = client.get("/v1/sensors?serial_number=sn-3").json()

    assert [s["id"] for s in body["items"]] == [3]


# ---------- Get ----------


def test_get_sensor_returns_the_api_shape(client, store):
    response = client.get("/v1/sensors/1")

    assert response.status_code == 200
    sensor = response.json()
    assert sensor["farm"] == {"id": 1, "name": "UG Farm 001"}
    assert sensor["sensor_type"] == {"id": 1, "name": "Temperature", "unit": "°C"}
    assert "farm_id" not in sensor
    assert "is_deleted" not in sensor


def test_get_missing_sensor_returns_404(client, store):
    assert client.get("/v1/sensors/999").status_code == 404


# ---------- Create ----------


def test_create_sensor_returns_201_and_the_new_sensor(client, store):
    response = client.post("/v1/sensors", json=NEW_SENSOR)

    assert response.status_code == 201
    assert response.json()["serial_number"] == "SN-NEW"
    assert response.json()["farm"]["id"] == 1
    assert store.commits == 1


def test_create_sensor_with_a_taken_serial_returns_409(client, store):
    response = client.post("/v1/sensors", json={**NEW_SENSOR, "serial_number": "SN-1"})

    assert response.status_code == 409
    assert response.json()["error"]["details"][0]["field"] == "serial_number"
    assert store.commits == 0


@pytest.mark.parametrize(
    ("change", "field"),
    [({"farm_id": 999}, "farm_id"), ({"sensor_type_id": 999}, "sensor_type_id")],
)
def test_create_sensor_with_a_missing_reference_returns_422(
    client, store, change, field
):
    response = client.post("/v1/sensors", json={**NEW_SENSOR, **change})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_reference"
    assert error["details"][0]["field"] == field
    assert store.commits == 0


def test_create_sensor_on_a_deleted_farm_returns_422(client, store):
    store.deleted_farm_ids.add(1)

    response = client.post("/v1/sensors", json=NEW_SENSOR)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_reference"


@pytest.mark.parametrize("change", [{"serial_number": ""}, {"farm_id": 0}, {"id": 5}])
def test_create_sensor_with_invalid_input_returns_422(client, store, change):
    response = client.post("/v1/sensors", json={**NEW_SENSOR, **change})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------- Update ----------


def test_update_sensor_changes_only_the_fields_sent(client, store):
    response = client.patch("/v1/sensors/1", json={"sensor_type_id": 2})

    assert response.status_code == 200
    sensor = response.json()
    assert sensor["sensor_type"]["name"] == "Humidity"
    assert sensor["serial_number"] == "SN-1"


def test_update_sensor_cannot_change_its_farm(client, store):
    response = client.patch("/v1/sensors/1", json={"farm_id": 2})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert store.sensors[1].farm_id == 1
    assert store.commits == 0


def test_update_sensor_to_a_taken_serial_returns_409(client, store):
    response = client.patch("/v1/sensors/1", json={"serial_number": "SN-2"})

    assert response.status_code == 409


def test_update_sensor_with_a_missing_type_returns_422(client, store):
    response = client.patch("/v1/sensors/1", json={"sensor_type_id": 999})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_reference"


def test_update_missing_sensor_returns_404(client, store):
    response = client.patch("/v1/sensors/999", json={"sensor_type_id": 1})

    assert response.status_code == 404


# ---------- Soft delete ----------


def test_delete_sensor_returns_204(client, store):
    response = client.delete("/v1/sensors/1")

    assert response.status_code == 204
    assert store.sensors[1].is_deleted is True
    assert store.commits == 1


def test_deleted_sensor_returns_404_and_is_not_listed(client, store):
    client.delete("/v1/sensors/1")

    assert client.get("/v1/sensors/1").status_code == 404
    assert [s["id"] for s in client.get("/v1/sensors").json()["items"]] == [2, 3]


def test_delete_missing_sensor_returns_404(client, store):
    response = client.delete("/v1/sensors/999")

    assert response.status_code == 404
    assert store.commits == 0


def test_serial_of_a_deleted_sensor_stays_taken(client, store):
    client.delete("/v1/sensors/1")

    response = client.post("/v1/sensors", json={**NEW_SENSOR, "serial_number": "SN-1"})

    assert response.status_code == 409
