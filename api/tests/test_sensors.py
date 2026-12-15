from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from api.data_access.sensors import get_sensor_repository
from api.main import API_V1_PREFIX

pytestmark = pytest.mark.usefixtures("fixed_clock")

VALID = {"farm_id": 1, "sensor_type_id": 1, "serial_number": "UG-001-1-4E80F1"}
TEMPERATURE = {
    "id": 1,
    "name": "Temperature",
    "description": "Ambient temperature",
    "unit": "°C",
    "normal_min": 18.0,
    "normal_max": 25.0,
}
HUMIDITY = {
    "id": 2,
    "name": "Humidity",
    "description": "Relative humidity",
    "unit": "%",
    "normal_min": 50.0,
    "normal_max": 70.0,
}


class FakeSensorStore:
    farm_ids = {1, 2}
    sensor_types = {1: SimpleNamespace(**TEMPERATURE), 2: SimpleNamespace(**HUMIDITY)}

    def __init__(self):
        self.rows = {}
        self.list_calls = []

    def _view(self, row):
        return SimpleNamespace(
            **row, sensor_type=self.sensor_types[row["sensor_type_id"]]
        )

    def list_sensors(self, limit, offset, farm_id, sensor_type_id):
        self.list_calls.append((limit, offset, farm_id, sensor_type_id))
        rows = [
            row
            for row in self.rows.values()
            if not row["is_deleted"]
            and farm_id in (None, row["farm_id"])
            and sensor_type_id in (None, row["sensor_type_id"])
        ]
        return [self._view(row) for row in rows[offset : offset + limit]], len(rows)

    def get_sensor(self, sensor_id):
        row = self.rows.get(sensor_id)
        if row is None or row["is_deleted"]:
            return None
        return self._view(row)

    def serial_number_taken(self, serial_number, exclude_id=None):
        return any(
            row["serial_number"] == serial_number and row["id"] != exclude_id
            for row in self.rows.values()
        )

    def farm_exists(self, farm_id):
        return farm_id in self.farm_ids

    def sensor_type_exists(self, type_id):
        return type_id in self.sensor_types

    def create_sensor(self, values):
        sensor_id = len(self.rows) + 1
        self.rows[sensor_id] = {**values, "id": sensor_id, "is_deleted": False}
        return sensor_id

    def update_sensor(self, sensor_id, changes):
        self.rows[sensor_id].update(changes)


def add_sensor(
    store, serial_number="UG-001-1-4E80F1", farm_id=1, type_id=1, is_deleted=False
):
    sensor_id = len(store.rows) + 1
    store.rows[sensor_id] = {
        "id": sensor_id,
        "farm_id": farm_id,
        "sensor_type_id": type_id,
        "serial_number": serial_number,
        "created_at": 100,
        "updated_at": 100,
        "is_deleted": is_deleted,
    }
    return sensor_id


@pytest.fixture
def store(client):
    fake = FakeSensorStore()
    client.app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake


def test_list_returns_a_page_with_the_sensor_type(client, store):
    add_sensor(store)

    response = client.get(f"{API_V1_PREFIX}/sensors")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 1,
                "farm_id": 1,
                "serial_number": "UG-001-1-4E80F1",
                "sensor_type": TEMPERATURE,
                "created_at": 100,
                "updated_at": 100,
            }
        ],
        "total": 1,
        "limit": 25,
        "offset": 0,
    }


def test_list_filters_by_farm_and_type(client, store):
    add_sensor(store, serial_number="A", farm_id=1, type_id=1)
    add_sensor(store, serial_number="B", farm_id=2, type_id=1)
    add_sensor(store, serial_number="C", farm_id=2, type_id=2)

    response = client.get(f"{API_V1_PREFIX}/sensors?farm_id=2&sensor_type_id=2")

    body = response.json()
    assert store.list_calls == [(25, 0, 2, 2)]
    assert [sensor["serial_number"] for sensor in body["items"]] == ["C"]
    assert body["total"] == 1


def test_list_passes_paging_to_the_store(client, store):
    client.get(f"{API_V1_PREFIX}/sensors?limit=10&offset=5")

    assert store.list_calls == [(10, 5, None, None)]


@pytest.mark.parametrize(
    "query", ["farm_id=0", "sensor_type_id=abc", "limit=0", "offset=-1"]
)
def test_list_rejects_bad_query(client, store, query):
    response = client.get(f"{API_V1_PREFIX}/sensors?{query}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.list_calls == []


def test_get_returns_the_sensor(client, store):
    add_sensor(store)

    response = client.get(f"{API_V1_PREFIX}/sensors/1")

    assert response.status_code == 200
    assert response.json()["sensor_type"] == TEMPERATURE


def test_get_missing_sensor_is_404(client, store):
    response = client.get(f"{API_V1_PREFIX}/sensors/99")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Sensor 99 not found",
        "details": None,
    }


@pytest.mark.parametrize("sensor_id", ["0", "abc", "9223372036854775808"])
def test_get_rejects_invalid_id(client, store, sensor_id):
    response = client.get(f"{API_V1_PREFIX}/sensors/{sensor_id}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_create_returns_201_with_location_and_timestamps(client, store):
    response = client.post(f"{API_V1_PREFIX}/sensors", json=VALID)

    assert response.status_code == 201
    assert urlsplit(response.headers["location"]).path == (f"{API_V1_PREFIX}/sensors/1")
    assert response.json() == {
        "id": 1,
        "farm_id": 1,
        "serial_number": "UG-001-1-4E80F1",
        "sensor_type": TEMPERATURE,
        "created_at": 1000,
        "updated_at": 1000,
    }


def test_create_with_a_taken_serial_number_is_409(client, store):
    add_sensor(store)

    response = client.post(f"{API_V1_PREFIX}/sensors", json=VALID)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert len(store.rows) == 1


def test_create_with_the_serial_number_of_a_deleted_sensor_is_409(client, store):
    add_sensor(store, is_deleted=True)

    assert client.post(f"{API_V1_PREFIX}/sensors", json=VALID).status_code == 409


@pytest.mark.parametrize(
    ("field", "label"), [("farm_id", "Farm"), ("sensor_type_id", "Sensor type")]
)
def test_create_with_unknown_reference_is_422(client, store, field, label):
    response = client.post(f"{API_V1_PREFIX}/sensors", json={**VALID, field: 99})

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_reference",
        "message": f"{label} 99 does not exist",
        "details": None,
    }
    assert store.rows == {}


@pytest.mark.parametrize(
    "change",
    [
        {"serial_number": ""},
        {"serial_number": "x" * 51},
        {"farm_id": 0},
        {"sensor_type_id": "x"},
        {"unknown": 1},
    ],
)
def test_create_rejects_an_invalid_body(client, store, change):
    response = client.post(f"{API_V1_PREFIX}/sensors", json={**VALID, **change})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.rows == {}


def test_create_names_every_missing_field(client, store):
    response = client.post(f"{API_V1_PREFIX}/sensors", json={})

    fields = {detail["field"] for detail in response.json()["details"]}
    assert fields == {"body.farm_id", "body.sensor_type_id", "body.serial_number"}


def test_update_changes_only_the_sent_fields(client, store):
    add_sensor(store)

    response = client.patch(
        f"{API_V1_PREFIX}/sensors/1", json={"serial_number": "NEW-001"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["serial_number"] == "NEW-001"
    assert body["sensor_type"] == TEMPERATURE
    assert body["created_at"] == 100
    assert body["updated_at"] == 1000


def test_update_can_change_the_sensor_type(client, store):
    add_sensor(store)

    response = client.patch(f"{API_V1_PREFIX}/sensors/1", json={"sensor_type_id": 2})

    assert response.json()["sensor_type"] == HUMIDITY


def test_update_cannot_change_the_farm(client, store):
    add_sensor(store, farm_id=1)

    response = client.patch(f"{API_V1_PREFIX}/sensors/1", json={"farm_id": 2})

    assert response.status_code == 422
    assert response.json()["details"][0]["field"] == "body.farm_id"
    assert store.rows[1]["farm_id"] == 1
    assert store.rows[1]["updated_at"] == 100


def test_update_keeping_its_own_serial_number_is_allowed(client, store):
    add_sensor(store)

    response = client.patch(
        f"{API_V1_PREFIX}/sensors/1", json={"serial_number": "UG-001-1-4E80F1"}
    )

    assert response.status_code == 200


def test_update_to_the_serial_number_of_another_sensor_is_409(client, store):
    add_sensor(store, serial_number="FIRST")
    add_sensor(store, serial_number="SECOND")

    response = client.patch(
        f"{API_V1_PREFIX}/sensors/1", json={"serial_number": "SECOND"}
    )

    assert response.status_code == 409
    assert store.rows[1]["serial_number"] == "FIRST"


def test_update_missing_sensor_is_404(client, store):
    assert (
        client.patch(
            f"{API_V1_PREFIX}/sensors/99", json={"serial_number": "x"}
        ).status_code
        == 404
    )


def test_update_with_unknown_sensor_type_is_422(client, store):
    add_sensor(store)

    response = client.patch(f"{API_V1_PREFIX}/sensors/1", json={"sensor_type_id": 99})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_reference"
    assert store.rows[1]["updated_at"] == 100


@pytest.mark.parametrize(
    "body",
    [{"serial_number": None}, {"serial_number": ""}, {"id": 5}, {"is_deleted": True}],
)
def test_update_rejects_an_invalid_body(client, store, body):
    add_sensor(store)

    response = client.patch(f"{API_V1_PREFIX}/sensors/1", json=body)

    assert response.status_code == 422
    assert store.rows[1]["updated_at"] == 100
    assert store.rows[1]["is_deleted"] is False


def test_delete_marks_the_sensor_deleted_and_refreshes_updated_at(client, store):
    add_sensor(store)

    response = client.delete(f"{API_V1_PREFIX}/sensors/1")

    assert response.status_code == 204
    assert response.content == b""
    assert store.rows[1]["is_deleted"] is True
    assert store.rows[1]["updated_at"] == 1000
    assert store.rows[1]["created_at"] == 100
    assert client.get(f"{API_V1_PREFIX}/sensors/1").status_code == 404


def test_delete_missing_sensor_is_404(client, store):
    assert client.delete(f"{API_V1_PREFIX}/sensors/99").status_code == 404
