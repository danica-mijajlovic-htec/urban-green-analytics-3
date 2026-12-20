from decimal import Decimal

import pytest

from api.authorization import Access
from api.exceptions import ForbiddenError, NotFoundError, UnprocessableError
from api.schemas.farms import FarmFilters, FarmUpdate
from api.schemas.harvests import HarvestCreate, HarvestFilters, HarvestUpdate
from api.schemas.sensors import SensorCreate, SensorFilters, SensorUpdate
from api.services.farms import FarmService
from api.services.harvests import HarvestService
from api.services.sensors import SensorService
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.fake_harvest_store import FakeHarvestStore
from api.tests.test_farm_service import NEW_FARM

ADMIN = Access(None)
OPERATOR = Access(frozenset({1}))  # farm 2 is the one next to theirs


# ---------- harvests ----------


@pytest.fixture
def harvest_store() -> FakeHarvestStore:
    store = FakeHarvestStore()
    store.put(farm_id=1)  # harvest 1
    store.put(farm_id=2)  # harvest 2
    return store


@pytest.fixture
def harvests(harvest_store) -> HarvestService:
    return HarvestService(harvest_store, clock=lambda: 5000)


def new_harvest(farm_id: int) -> HarvestCreate:
    return HarvestCreate(
        farm_id=farm_id,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=Decimal("5.00"),
        harvested_at=100,
    )


def test_the_list_and_its_total_hold_only_the_scope(harvests):
    page = harvests.list_harvests(OPERATOR, HarvestFilters())

    assert [item.id for item in page.items] == [1]
    assert page.total == 1


def test_a_farm_filter_outside_the_scope_finds_nothing(harvests):
    page = harvests.list_harvests(OPERATOR, HarvestFilters(farm_id=2))

    assert page.items == []
    assert page.total == 0


def test_a_harvest_of_another_farm_is_not_found(harvests):
    with pytest.raises(NotFoundError):
        harvests.get_harvest(OPERATOR, 2)


@pytest.mark.parametrize(
    "farm_id", [2, 3, 99], ids=["neighbour", "deleted", "does-not-exist"]
)
def test_creating_on_a_farm_that_is_not_yours_is_forbidden(
    harvests, harvest_store, farm_id
):
    with pytest.raises(ForbiddenError) as error:
        harvests.create_harvest(OPERATOR, new_harvest(farm_id))

    assert error.value.details[0]["field"] == "body.farm_id"
    assert len(harvest_store.harvests) == 2


def test_an_admin_gets_422_for_a_farm_that_does_not_exist(harvests):
    with pytest.raises(UnprocessableError) as error:
        harvests.create_harvest(ADMIN, new_harvest(99))

    assert error.value.details[0]["field"] == "body.farm_id"


def test_an_operator_logs_a_harvest_on_their_own_farm(harvests):
    harvest = harvests.create_harvest(OPERATOR, new_harvest(1))

    assert harvest.farm.id == 1


def test_updating_a_harvest_of_another_farm_is_not_found(harvests, harvest_store):
    with pytest.raises(NotFoundError):
        harvests.update_harvest(OPERATOR, 2, HarvestUpdate(weight_kg=Decimal("1.00")))

    assert harvest_store.harvests[2].weight_kg == Decimal("10.00")


@pytest.mark.parametrize("farm_id", [2, 99], ids=["neighbour", "does-not-exist"])
def test_moving_a_harvest_to_a_farm_that_is_not_yours_is_forbidden(
    harvests, harvest_store, farm_id
):
    with pytest.raises(ForbiddenError):
        harvests.update_harvest(OPERATOR, 1, HarvestUpdate(farm_id=farm_id))

    assert harvest_store.harvests[1].farm_id == 1


def test_an_operator_may_resend_their_own_farm_and_change_other_fields(harvests):
    updated = harvests.update_harvest(
        OPERATOR, 1, HarvestUpdate(farm_id=1, weight_kg=Decimal("7.00"))
    )

    assert updated.farm.id == 1
    assert updated.weight_kg == 7


def test_an_admin_may_move_a_harvest_to_another_farm(harvests):
    updated = harvests.update_harvest(ADMIN, 1, HarvestUpdate(farm_id=2))

    assert updated.farm.id == 2


def test_deleting_a_harvest_of_another_farm_is_not_found(harvests, harvest_store):
    with pytest.raises(NotFoundError):
        harvests.delete_harvest(OPERATOR, 2)

    assert harvest_store.harvests[2].is_deleted is False


# ---------- farms and sensors ----------


@pytest.fixture
def world():
    store = FakeFarmSensorStore()
    farms = FarmService(store, clock=lambda: 100)
    sensors = SensorService(store, clock=lambda: 100)
    farms.create_farm(NEW_FARM)  # farm 1
    farms.create_farm(NEW_FARM.model_copy(update={"name": "Farm B"}))  # farm 2
    for farm_id, serial in ((1, "S-1"), (2, "S-2")):
        sensors.create_sensor(
            ADMIN,
            SensorCreate(farm_id=farm_id, sensor_type_id=1, serial_number=serial),
        )
    return store, farms, sensors


def test_farms_outside_the_scope_are_invisible_and_untouchable(world):
    store, farms, _ = world

    page = farms.list_farms(OPERATOR, FarmFilters())
    assert [farm.id for farm in page.items] == [1]
    assert page.total == 1
    with pytest.raises(NotFoundError):
        farms.get_farm(OPERATOR, 2)
    with pytest.raises(NotFoundError):
        farms.update_farm(OPERATOR, 2, FarmUpdate(growing_beds=5))
    with pytest.raises(NotFoundError):
        farms.delete_farm(OPERATOR, 2)
    assert store.farms[2].is_deleted is False
    assert store.farms[2].growing_beds == 100


def test_sensors_outside_the_scope_are_invisible_and_untouchable(world):
    store, _, sensors = world

    page = sensors.list_sensors(OPERATOR, SensorFilters())
    assert [sensor.id for sensor in page.items] == [1]
    assert page.total == 1
    with pytest.raises(NotFoundError):
        sensors.get_sensor(OPERATOR, 2)
    with pytest.raises(NotFoundError):
        sensors.update_sensor(OPERATOR, 2, SensorUpdate(serial_number="X"))
    with pytest.raises(NotFoundError):
        sensors.delete_sensor(OPERATOR, 2)
    assert store.sensors[2].serial_number == "S-2"
    assert store.sensors[2].is_deleted is False


@pytest.mark.parametrize("farm_id", [2, 99], ids=["neighbour", "does-not-exist"])
def test_a_sensor_cannot_be_created_on_a_farm_outside_the_scope(world, farm_id):
    _, _, sensors = world

    with pytest.raises(ForbiddenError):
        sensors.create_sensor(
            OPERATOR,
            SensorCreate(farm_id=farm_id, sensor_type_id=1, serial_number="NEW"),
        )
