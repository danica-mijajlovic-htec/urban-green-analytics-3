from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.data_access.models.farm import Farm
from api.data_access.models.sensor import Sensor
from api.errors import ApplicationError, ErrorCode
from api.main import app
from api.routers.sensors import get_sensor_store
from api.services.sensors import SensorStore


@pytest.fixture
def sensor_data():
    return {
        "farm_id": 1,
        "sensor_type_id": 1,
        "serial_number": "TEST-SENSOR-001",
    }


@pytest.fixture
def sensor_client(sensor_data):
    sensor = Sensor(
        **sensor_data,
        id=1,
        created_at=1000,
        updated_at=1000,
        is_deleted=False,
        farm=Farm(id=1, name="Test Farm"),
        sensor_type=None,
    )

    store = Mock(spec=SensorStore)
    store.list_sensors.return_value = ([sensor], 1)
    store.get_sensor.return_value = sensor
    store.create_sensor.return_value = sensor
    store.update_sensor.return_value = sensor
    store.farm_exists.return_value = True
    store.sensor_type_exists.return_value = True

    app.dependency_overrides[get_sensor_store] = lambda: store

    try:
        yield TestClient(app), store
    finally:
        app.dependency_overrides.pop(get_sensor_store, None)


def test_list_sensors(sensor_client):
    client, store = sensor_client

    response = client.get(
        "/v1/sensors?limit=2&offset=1&farm_id=1&sensor_type_id=1&serial_number=TEST"
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    filters = store.list_sensors.call_args.kwargs

    assert filters["limit"] == 2
    assert filters["offset"] == 1
    assert filters["farm_id"] == 1
    assert filters["sensor_type_id"] == 1
    assert filters["serial_number"] == "TEST"


def test_get_sensor(sensor_client):
    client, _ = sensor_client

    response = client.get("/v1/sensors/1")

    assert response.status_code == 200
    assert response.json()["farm"]["id"] == 1


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_missing_sensor(sensor_client, method):
    client, store = sensor_client
    store.get_sensor.return_value = None

    kwargs = {"json": {"serial_number": "NEW"}} if method == "patch" else {}

    response = getattr(client, method)("/v1/sensors/999", **kwargs)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_create_sensor(sensor_client, sensor_data):
    client, store = sensor_client

    response = client.post("/v1/sensors", json=sensor_data)

    assert response.status_code == 201
    assert response.headers["Location"].endswith("/v1/sensors/1")

    store.farm_exists.assert_called_once_with(1)
    store.sensor_type_exists.assert_called_once_with(1)
    store.create_sensor.assert_called_once()
    store.commit.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("farm_id", 0),
        ("sensor_type_id", -1),
        ("serial_number", ""),
        ("serial_number", "   "),
        ("serial_number", "A" * 51),
        ("is_deleted", True),
    ],
)
def test_invalid_sensor_data(sensor_client, sensor_data, field, value):
    client, store = sensor_client
    sensor_data[field] = value

    response = client.post("/v1/sensors", json=sensor_data)

    assert response.status_code == 422
    store.create_sensor.assert_not_called()


@pytest.mark.parametrize(
    "dependency",
    ["farm_exists", "sensor_type_exists"],
)
def test_invalid_sensor_reference(sensor_client, sensor_data, dependency):
    client, store = sensor_client
    getattr(store, dependency).return_value = False

    response = client.post("/v1/sensors", json=sensor_data)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"
    store.create_sensor.assert_not_called()


def test_duplicate_sensor(sensor_client, sensor_data):
    client, store = sensor_client

    store.create_sensor.side_effect = ApplicationError(
        ErrorCode.DUPLICATE_RESOURCE,
        "Serial number already exists.",
    )

    response = client.post("/v1/sensors", json=sensor_data)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RESOURCE"


def test_patch_sensor(sensor_client):
    client, store = sensor_client

    response = client.patch(
        "/v1/sensors/1",
        json={"serial_number": "UPDATED"},
    )

    assert response.status_code == 200

    patch = store.update_sensor.call_args.args[1]

    assert patch == {"serial_number": "UPDATED"}
    store.commit.assert_called_once()

    store.farm_exists.assert_not_called()
    store.sensor_type_exists.assert_not_called()


def test_patch_invalid_sensor_type(sensor_client):
    client, store = sensor_client
    store.sensor_type_exists.return_value = False

    response = client.patch(
        "/v1/sensors/1",
        json={"sensor_type_id": 999},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"

    store.update_sensor.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"serial_number": None},
        {"sensor_type_id": None},
        {"farm_id": 2},
        {"updated_at": 2000},
    ],
)
def test_invalid_sensor_patch(sensor_client, payload):
    client, store = sensor_client

    response = client.patch("/v1/sensors/1", json=payload)

    assert response.status_code == 422
    store.update_sensor.assert_not_called()


def test_delete_sensor(sensor_client):
    client, store = sensor_client

    response = client.delete("/v1/sensors/1")

    assert response.status_code == 204
    assert response.content == b""
    store.delete_sensor.assert_called_once()
    store.commit.assert_called_once()


def test_sensor_store_dependency():
    session = Mock()

    assert get_sensor_store(session).session is session


def test_unversioned_sensors_route(sensor_client):
    client, _ = sensor_client

    assert client.get("/sensors").status_code == 404
