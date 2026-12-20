import itertools

import pytest

from api.authorization import Access
from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.farms import FarmCreate, FarmUpdate
from api.schemas.sensors import SensorCreate
from api.services.farms import FarmService
from api.services.sensors import SensorService
from api.tests.fake_farm_store import FakeFarmSensorStore

EVERYTHING = Access(None)

NEW_FARM = FarmCreate(
    name="Farm A",
    street_address="Main street 1",
    city_id=1,
    latitude=52.5,
    longitude=13.3,
    infrastructure_type_id=1,
    growing_system_type_id=1,
    floor_area_sq_m=1000,
    growing_beds=100,
)


@pytest.fixture
def store() -> FakeFarmSensorStore:
    return FakeFarmSensorStore()


@pytest.fixture
def clock():
    ticks = itertools.count(100, 100)  # 100, 200, 300, ...
    return lambda: next(ticks)


@pytest.fixture
def farms(store, clock) -> FarmService:
    return FarmService(store, clock)


@pytest.fixture
def sensors(store, clock) -> SensorService:
    return SensorService(store, clock)


def new_sensor(farm_id: int, serial: str) -> SensorCreate:
    return SensorCreate(farm_id=farm_id, sensor_type_id=1, serial_number=serial)


def test_create_sets_both_timestamps(farms):
    farm = farms.create_farm(NEW_FARM)

    assert farm.created_at == farm.updated_at == 100


def test_update_changes_updated_at_but_never_created_at(farms):
    farm = farms.create_farm(NEW_FARM)

    updated = farms.update_farm(EVERYTHING, farm.id, FarmUpdate(growing_beds=120))

    assert updated.growing_beds == 120
    assert updated.created_at == 100
    assert updated.updated_at == 200


def test_update_may_move_the_farm_to_another_city(farms):
    farm = farms.create_farm(NEW_FARM)

    updated = farms.update_farm(EVERYTHING, farm.id, FarmUpdate(city_id=2))

    assert updated.location.city.name == "Belgrade"


def test_location_is_one_object_for_the_client(farms):
    farm = farms.create_farm(NEW_FARM)

    assert farm.location.street_address == "Main street 1"
    assert farm.location.city.country == "Germany"
    assert farm.location.latitude == 52.5


def test_every_unknown_reference_is_reported_at_once(farms):
    data = NEW_FARM.model_copy(
        update={"city_id": 9, "infrastructure_type_id": 9, "growing_system_type_id": 1}
    )

    with pytest.raises(UnprocessableError) as error:
        farms.create_farm(data)

    fields = {detail["field"] for detail in error.value.details}
    assert fields == {"body.city_id", "body.infrastructure_type_id"}


def test_deleting_a_farm_deletes_its_sensors_in_the_same_step(farms, sensors, store):
    farm_a = farms.create_farm(NEW_FARM)  # 100
    farm_b = farms.create_farm(NEW_FARM.model_copy(update={"name": "Farm B"}))  # 200
    on_a = sensors.create_sensor(EVERYTHING, new_sensor(farm_a.id, "A-1"))  # 300
    on_b = sensors.create_sensor(EVERYTHING, new_sensor(farm_b.id, "B-1"))  # 400

    farms.delete_farm(EVERYTHING, farm_a.id)  # 500

    assert store.farms[farm_a.id].is_deleted is True
    assert store.farms[farm_a.id].created_at == 100
    assert store.farms[farm_a.id].updated_at == 500
    assert store.sensors[on_a.id].is_deleted is True
    assert store.sensors[on_a.id].created_at == 300
    assert store.sensors[on_a.id].updated_at == 500
    assert store.sensors[on_b.id].is_deleted is False
    assert store.sensors[on_b.id].updated_at == 400


def test_update_is_404_if_the_farm_vanishes_meanwhile(farms, store, monkeypatch):
    farm = farms.create_farm(NEW_FARM)
    monkeypatch.setattr(store, "update_farm", lambda access, farm_id, values: None)

    with pytest.raises(NotFoundError):
        farms.update_farm(EVERYTHING, farm.id, FarmUpdate(growing_beds=5))
