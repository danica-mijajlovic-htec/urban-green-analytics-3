import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.sensors import SensorRepository
from api.models import Base, Sensor, SensorType

TIMES = {"created_at": 1, "updated_at": 1, "is_deleted": False}


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    SensorType(
                        id=1,
                        name="Temperature",
                        description="-",
                        unit="C",
                        normal_min=0,
                        normal_max=40,
                        **TIMES,
                    ),
                    # Sensor n is on farm n.
                    *(
                        Sensor(
                            id=n,
                            farm_id=n,
                            sensor_type_id=1,
                            serial_number=f"S-{n}",
                            **TIMES,
                        )
                        for n in range(1, 5)
                    ),
                ]
            )
            session.commit()
            yield SensorRepository(session)
    finally:
        engine.dispose()


def list_sensors(repository, farm_ids, limit=50):
    return repository.list_sensors(
        limit=limit,
        offset=0,
        farm_id=None,
        sensor_type_id=None,
        farm_ids=farm_ids,
    )


def test_the_query_keeps_only_sensors_of_the_given_farms(repository):
    sensors, total = list_sensors(repository, frozenset({2, 4}), limit=1)

    assert [s.id for s in sensors] == [2]
    assert total == 2


def test_no_farms_means_no_sensors(repository):
    assert list_sensors(repository, frozenset()) == ([], 0)


def test_none_means_every_farm(repository):
    _, total = list_sensors(repository, None)

    assert total == 4


def test_a_sensor_outside_the_given_farms_is_not_found(repository):
    assert repository.get_sensor(3, farm_ids=frozenset({1})) is None
    assert repository.get_sensor(1, farm_ids=frozenset({1})).id == 1
