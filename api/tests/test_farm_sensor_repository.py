import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.data_access.farms import FarmRepository
from api.data_access.sensors import SensorRepository
from api.models import (
    Base,
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Sensor,
    SensorType,
)

TIMES = {"created_at": 1000, "updated_at": 1000}
MANAGER_SCOPE = frozenset({1, 3, 4})


def farm(farm_id, is_deleted=False):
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
        is_deleted=is_deleted,
        **TIMES,
    )


def sensor(sensor_id, farm_id, is_deleted=False):
    return Sensor(
        id=sensor_id,
        farm_id=farm_id,
        sensor_type_id=1,
        serial_number=f"SN-{sensor_id}",
        is_deleted=is_deleted,
        **TIMES,
    )


@pytest.fixture
def repositories():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            session.add_all(
                [
                    City(
                        id=1,
                        name="Berlin",
                        region="Berlin",
                        country="Germany",
                        **TIMES,
                    ),
                    InfrastructureType(
                        id=1,
                        name="Greenhouse",
                        description="Greenhouse",
                        **TIMES,
                    ),
                    GrowingSystemType(
                        id=1,
                        name="Hydroponics",
                        description="Hydroponics",
                        **TIMES,
                    ),
                    SensorType(
                        id=1,
                        name="Temperature",
                        description="Temperature sensor",
                        unit="C",
                        normal_min=0,
                        normal_max=50,
                        **TIMES,
                    ),
                ]
            )

            session.flush()

            session.add_all(
                [
                    farm(1),
                    farm(2),
                    farm(3),
                    farm(4, is_deleted=True),
                ]
            )

            session.flush()

            session.add_all(
                [
                    sensor(11, 1),
                    sensor(12, 2),
                    sensor(13, 3),
                    sensor(14, 1),
                    sensor(15, 1, is_deleted=True),
                    sensor(16, 4, is_deleted=True),
                ]
            )

            session.commit()

            yield (
                FarmRepository(session),
                SensorRepository(session),
            )

    finally:
        engine.dispose()


def list_farms(repository, scope, **overrides):
    filters = {
        "limit": 20,
        "offset": 0,
        "city_id": None,
        "infrastructure_type_id": None,
        "growing_system_type_id": None,
        "name": None,
    }
    filters.update(overrides)

    return repository.list_farms(
        farm_scope=scope,
        **filters,
    )


def list_sensors(repository, scope, **overrides):
    filters = {
        "limit": 20,
        "offset": 0,
        "farm_id": None,
        "sensor_type_id": None,
    }
    filters.update(overrides)

    return repository.list_sensors(
        farm_scope=scope,
        **filters,
    )


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        (None, [1, 2, 3]),
        (MANAGER_SCOPE, [1, 3]),
        (frozenset(), []),
    ],
)
def test_farm_list_respects_scope(repositories, scope, expected):
    farms, _ = repositories

    rows, total = list_farms(farms, scope)

    assert [row.id for row in rows] == expected
    assert total == len(expected)


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        (None, [11, 12, 13, 14]),
        (MANAGER_SCOPE, [11, 13, 14]),
        (frozenset(), []),
    ],
)
def test_sensor_list_respects_scope(repositories, scope, expected):
    _, sensors = repositories

    rows, total = list_sensors(sensors, scope)

    assert [row.id for row in rows] == expected
    assert total == len(expected)


def test_farm_scope_is_applied_before_pagination(repositories):
    farms, _ = repositories

    rows, total = list_farms(
        farms,
        MANAGER_SCOPE,
        limit=1,
        offset=1,
    )

    assert [row.id for row in rows] == [3]
    assert total == 2


def test_sensor_scope_is_applied_before_pagination(repositories):
    _, sensors = repositories

    rows, total = list_sensors(
        sensors,
        MANAGER_SCOPE,
        limit=1,
        offset=1,
    )

    assert [row.id for row in rows] == [13]
    assert total == 3


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Farm 2", []),
        ("Farm 3", [3]),
    ],
)
def test_farm_filters_cannot_bypass_scope(
    repositories,
    name,
    expected,
):
    farms, _ = repositories

    rows, total = list_farms(
        farms,
        MANAGER_SCOPE,
        name=name,
    )

    assert [row.id for row in rows] == expected
    assert total == len(expected)


@pytest.mark.parametrize(
    ("farm_id", "expected"),
    [
        (1, [11, 14]),
        (2, []),
    ],
)
def test_sensor_filters_cannot_bypass_scope(
    repositories,
    farm_id,
    expected,
):
    _, sensors = repositories

    rows, total = list_sensors(
        sensors,
        MANAGER_SCOPE,
        farm_id=farm_id,
    )

    assert [row.id for row in rows] == expected
    assert total == len(expected)


def test_farm_single_lookup_respects_scope(repositories):
    farms, _ = repositories

    assert farms.get_farm(1, farm_scope=MANAGER_SCOPE) is not None
    assert farms.get_farm(2, farm_scope=MANAGER_SCOPE) is None
    assert farms.get_farm(4, farm_scope=MANAGER_SCOPE) is None
    assert farms.get_farm(999, farm_scope=MANAGER_SCOPE) is None


def test_sensor_single_lookup_respects_scope(repositories):
    _, sensors = repositories

    assert sensors.get_sensor(11, farm_scope=MANAGER_SCOPE) is not None
    assert sensors.get_sensor(12, farm_scope=MANAGER_SCOPE) is None
    assert sensors.get_sensor(15, farm_scope=MANAGER_SCOPE) is None
    assert sensors.get_sensor(999, farm_scope=MANAGER_SCOPE) is None


def test_farm_mutations_cannot_escape_scope(repositories):
    farms, _ = repositories

    result = farms.update_farm(
        2,
        {"name": "Unauthorized change"},
        farm_scope=MANAGER_SCOPE,
    )

    assert result is None

    farms.soft_delete_farm(
        2,
        now=2000,
        farm_scope=MANAGER_SCOPE,
    )

    unchanged = farms.get_farm(2, farm_scope=None)

    assert unchanged is not None
    assert unchanged.name == "Farm 2"
    assert unchanged.is_deleted is False


def test_sensor_mutations_cannot_escape_scope(repositories):
    _, sensors = repositories

    result = sensors.update_sensor(
        12,
        {"serial_number": "Unauthorized change"},
        farm_scope=MANAGER_SCOPE,
    )

    assert result is None

    sensors.soft_delete_sensor(
        12,
        now=2000,
        farm_scope=MANAGER_SCOPE,
    )

    unchanged = sensors.get_sensor(12, farm_scope=None)

    assert unchanged is not None
    assert unchanged.serial_number == "SN-12"
    assert unchanged.is_deleted is False
