import itertools

import pytest

from api.authorization import Access
from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.sensors import SensorCreate, SensorUpdate
from api.services.farms import FarmService
from api.services.sensors import SensorService
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.test_farm_service import NEW_FARM

EVERYTHING = Access(None)


@pytest.fixture
def store() -> FakeFarmSensorStore:
    return FakeFarmSensorStore()


@pytest.fixture
def services(store):
    ticks = itertools.count(100, 100)
    clock = lambda: next(ticks)  # noqa: E731
    return FarmService(store, clock), SensorService(store, clock)


def test_timestamps_follow_create_update_delete(services, store):
    farms, sensors = services
    farm = farms.create_farm(NEW_FARM)  # 100
    sensor = sensors.create_sensor(
        EVERYTHING,
        SensorCreate(farm_id=farm.id, sensor_type_id=1, serial_number="S-1"),
    )  # 200

    updated = sensors.update_sensor(
        EVERYTHING, sensor.id, SensorUpdate(sensor_type_id=2)
    )  # 300
    sensors.delete_sensor(EVERYTHING, sensor.id)  # 400

    assert sensor.created_at == sensor.updated_at == 200
    assert updated.created_at == 200
    assert updated.updated_at == 300
    assert updated.sensor_type.name == "Humidity"
    assert store.sensors[sensor.id].updated_at == 400
    assert store.sensors[sensor.id].created_at == 200


def test_a_sensor_cannot_be_created_in_a_deleted_farm(services):
    farms, sensors = services
    farm = farms.create_farm(NEW_FARM)
    farms.delete_farm(EVERYTHING, farm.id)

    with pytest.raises(UnprocessableError) as error:
        sensors.create_sensor(
            EVERYTHING,
            SensorCreate(farm_id=farm.id, sensor_type_id=1, serial_number="S-1"),
        )

    assert error.value.details[0]["field"] == "body.farm_id"


def test_serial_number_of_a_deleted_sensor_stays_reserved(services):
    farms, sensors = services
    farm = farms.create_farm(NEW_FARM)
    data = SensorCreate(farm_id=farm.id, sensor_type_id=1, serial_number="S-1")
    sensor = sensors.create_sensor(EVERYTHING, data)
    sensors.delete_sensor(EVERYTHING, sensor.id)

    with pytest.raises(ConflictError) as error:
        sensors.create_sensor(EVERYTHING, data)

    assert "deleted" in str(error.value)


def test_update_is_404_if_the_sensor_vanishes_meanwhile(services, store, monkeypatch):
    farms, sensors = services
    farm = farms.create_farm(NEW_FARM)
    sensor = sensors.create_sensor(
        EVERYTHING,
        SensorCreate(farm_id=farm.id, sensor_type_id=1, serial_number="S-1"),
    )
    monkeypatch.setattr(store, "update_sensor", lambda access, sensor_id, values: None)

    with pytest.raises(NotFoundError):
        sensors.update_sensor(EVERYTHING, sensor.id, SensorUpdate(sensor_type_id=2))
