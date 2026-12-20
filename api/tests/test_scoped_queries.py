from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.authorization import Access
from api.data_access.farms import FarmRepository
from api.data_access.harvests import HarvestRepository
from api.data_access.sensors import SensorRepository
from api.models import Base, Farm, Harvest, Sensor

ADMIN = Access(None)
MANAGER = Access(frozenset({1, 2}))
OPERATOR = Access(frozenset({1}))  # farm 2 is right next to theirs

STAMPS = {"created_at": 1, "updated_at": 1}


def farm(farm_id: int) -> Farm:
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=False,
        **STAMPS,
    )


def harvest(harvest_id: int, farm_id: int, deleted: bool = False) -> Harvest:
    return Harvest(
        id=harvest_id,
        farm_id=farm_id,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=Decimal("10.00"),
        harvested_at=harvest_id * 100,
        is_deleted=deleted,
        **STAMPS,
    )


def sensor(sensor_id: int, farm_id: int, deleted: bool = False) -> Sensor:
    return Sensor(
        id=sensor_id,
        farm_id=farm_id,
        sensor_type_id=1,
        serial_number=f"S-{sensor_id}",
        is_deleted=deleted,
        **STAMPS,
    )


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    farm(1),
                    farm(2),
                    farm(3),
                    harvest(1, 1),
                    harvest(2, 1),
                    harvest(3, 1),
                    harvest(4, 2),
                    harvest(5, 2),
                    harvest(6, 3),
                    harvest(7, 3),
                    harvest(8, 1, deleted=True),
                    sensor(1, 1),
                    sensor(2, 1),
                    sensor(3, 2),
                    sensor(4, 2),
                    sensor(5, 3),
                    sensor(6, 3),
                    sensor(7, 1, deleted=True),
                ]
            )
            session.commit()
            yield session
    finally:
        engine.dispose()


# ---------- helpers ----------


def harvest_page(session, access, **filters):
    arguments = {
        "limit": 50,
        "offset": 0,
        "farm_id": None,
        "crop_id": None,
        "quality_grade_id": None,
        "harvested_from": None,
        "harvested_to": None,
        "sort": "harvested_at",
        **filters,
    }
    rows, total = HarvestRepository(session).list_harvests(access, **arguments)
    return [row.id for row in rows], total


def sensor_page(session, access, **filters):
    arguments = {
        "limit": 50,
        "offset": 0,
        "farm_id": None,
        "sensor_type_id": None,
        **filters,
    }
    rows, total = SensorRepository(session).list_sensors(access, **arguments)
    return [row.id for row in rows], total


def farm_page(session, access, **filters):
    arguments = {
        "limit": 50,
        "offset": 0,
        "city_id": None,
        "infrastructure_type_id": None,
        "growing_system_type_id": None,
        "name": None,
        **filters,
    }
    rows, total = FarmRepository(session).list_farms(access, **arguments)
    return [row.id for row in rows], total


# ---------- harvests ----------


@pytest.mark.parametrize(
    ("access", "expected"),
    [
        (ADMIN, [1, 2, 3, 4, 5, 6, 7]),
        (MANAGER, [1, 2, 3, 4, 5]),
        (OPERATOR, [1, 2, 3]),
    ],
    ids=["admin", "manager", "operator"],
)
def test_harvest_list_holds_only_the_scope(session, access, expected):
    ids, total = harvest_page(session, access)

    assert ids == expected
    assert total == len(expected)


def test_harvest_total_and_pages_count_only_the_scope(session):
    ids, total = harvest_page(session, MANAGER, limit=2, offset=4)

    assert ids == [5]
    assert total == 5


@pytest.mark.parametrize("farm_id", [2, 3])
def test_filtering_on_a_farm_outside_the_scope_finds_nothing(session, farm_id):
    assert harvest_page(session, OPERATOR, farm_id=farm_id) == ([], 0)


def test_filtering_on_a_farm_inside_the_scope_still_works(session):
    assert harvest_page(session, OPERATOR, farm_id=1) == ([1, 2, 3], 3)


def test_other_filters_do_not_widen_the_scope(session):
    ids, total = harvest_page(session, OPERATOR, harvested_from=0, harvested_to=10_000)

    assert ids == [1, 2, 3]
    assert total == 3


@pytest.mark.parametrize(
    ("access", "harvest_id", "found"),
    [
        (OPERATOR, 1, True),
        (OPERATOR, 4, False),  # the neighbouring farm
        (OPERATOR, 6, False),
        (OPERATOR, 8, False),  # deleted
        (MANAGER, 4, True),
        (MANAGER, 6, False),
        (ADMIN, 6, True),
    ],
)
def test_harvest_lookup_by_id(session, access, harvest_id, found):
    result = HarvestRepository(session).get_harvest(access, harvest_id)

    assert (result is not None) is found


def test_an_update_outside_the_scope_changes_nothing(session):
    repository = HarvestRepository(session)

    result = repository.update_harvest(OPERATOR, 4, {"weight_kg": Decimal("99.00")})

    assert result is None
    assert repository.get_harvest(ADMIN, 4).weight_kg == Decimal("10.00")


def test_an_update_inside_the_scope_is_saved(session):
    repository = HarvestRepository(session)

    result = repository.update_harvest(OPERATOR, 1, {"weight_kg": Decimal("99.00")})

    assert result.weight_kg == Decimal("99.00")


def test_a_delete_outside_the_scope_changes_nothing(session):
    repository = HarvestRepository(session)

    repository.soft_delete_harvest(OPERATOR, 4, now=5)

    assert repository.get_harvest(ADMIN, 4) is not None


def test_a_delete_inside_the_scope_hides_the_harvest(session):
    repository = HarvestRepository(session)

    repository.soft_delete_harvest(OPERATOR, 1, now=5)

    assert repository.get_harvest(ADMIN, 1) is None


# ---------- sensors ----------


@pytest.mark.parametrize(
    ("access", "expected"),
    [
        (ADMIN, [1, 2, 3, 4, 5, 6]),
        (MANAGER, [1, 2, 3, 4]),
        (OPERATOR, [1, 2]),
    ],
    ids=["admin", "manager", "operator"],
)
def test_sensor_list_holds_only_the_scope(session, access, expected):
    ids, total = sensor_page(session, access)

    assert ids == expected
    assert total == len(expected)


def test_sensor_filters_cannot_leave_the_scope(session):
    assert sensor_page(session, OPERATOR, farm_id=2) == ([], 0)
    assert sensor_page(session, MANAGER, farm_id=2) == ([3, 4], 2)
    assert sensor_page(session, MANAGER, sensor_type_id=1, limit=1, offset=3) == (
        [4],
        4,
    )


@pytest.mark.parametrize(
    ("access", "sensor_id", "found"),
    [
        (OPERATOR, 1, True),
        (OPERATOR, 3, False),
        (MANAGER, 3, True),
        (MANAGER, 5, False),
        (ADMIN, 5, True),
        (ADMIN, 7, False),  # deleted
    ],
)
def test_sensor_lookup_by_id(session, access, sensor_id, found):
    result = SensorRepository(session).get_sensor(access, sensor_id)

    assert (result is not None) is found


def test_a_sensor_update_or_delete_outside_the_scope_changes_nothing(session):
    repository = SensorRepository(session)

    assert repository.update_sensor(MANAGER, 5, {"serial_number": "X"}) is None
    repository.soft_delete_sensor(MANAGER, 5, now=5)

    assert repository.get_sensor(ADMIN, 5).serial_number == "S-5"


# ---------- farms ----------


@pytest.mark.parametrize(
    ("access", "expected"),
    [(ADMIN, [1, 2, 3]), (MANAGER, [1, 2]), (OPERATOR, [1])],
    ids=["admin", "manager", "operator"],
)
def test_farm_list_holds_only_the_scope(session, access, expected):
    assert farm_page(session, access) == (expected, len(expected))


def test_a_name_filter_cannot_leave_the_scope(session):
    assert farm_page(session, OPERATOR, name="Farm") == ([1], 1)
    assert farm_page(session, OPERATOR, name="Farm 2") == ([], 0)


def test_farm_lookup_by_id(session):
    repository = FarmRepository(session)

    assert repository.get_farm(OPERATOR, 1) is not None
    assert repository.get_farm(OPERATOR, 2) is None
    assert repository.get_farm(MANAGER, 2) is not None
    assert repository.get_farm(MANAGER, 3) is None


def test_a_farm_update_or_delete_outside_the_scope_changes_nothing(session):
    repository = FarmRepository(session)

    assert repository.update_farm(OPERATOR, 2, {"name": "Taken over"}) is None
    repository.soft_delete_farm(OPERATOR, 2, now=5)

    assert repository.get_farm(ADMIN, 2).name == "Farm 2"
    assert sensor_page(session, MANAGER, farm_id=2) == ([3, 4], 2)


def test_deleting_a_farm_inside_the_scope_deletes_its_sensors(session):
    FarmRepository(session).soft_delete_farm(ADMIN, 3, now=5)

    assert farm_page(session, ADMIN) == ([1, 2], 2)
    assert sensor_page(session, ADMIN) == ([1, 2, 3, 4], 4)
