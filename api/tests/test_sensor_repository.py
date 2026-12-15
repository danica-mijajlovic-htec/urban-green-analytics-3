import pytest
from sqlalchemy import event

from api.data_access.sensors import SensorRepository
from api.models import Sensor

pytestmark = pytest.mark.filterwarnings("ignore:Dialect sqlite")


def make_sensor(sensor_id, farm_id=1, sensor_type_id=1, is_deleted=False):
    return Sensor(
        id=sensor_id,
        farm_id=farm_id,
        sensor_type_id=sensor_type_id,
        serial_number=f"UG-{farm_id}-{sensor_id}",
        created_at=1,
        updated_at=1,
        is_deleted=is_deleted,
    )


def test_list_filters_by_farm_and_type(session):
    session.add_all(
        [
            make_sensor(1, farm_id=1),
            make_sensor(2, farm_id=2),
            make_sensor(3, farm_id=2, sensor_type_id=2),
        ]
    )
    session.commit()
    repository = SensorRepository(session)

    by_farm, farm_total = repository.list_sensors(10, 0, farm_id=2, sensor_type_id=None)
    by_both, both_total = repository.list_sensors(10, 0, farm_id=2, sensor_type_id=2)

    assert [sensor.id for sensor in by_farm] == [2, 3]
    assert farm_total == 2
    assert [sensor.id for sensor in by_both] == [3]
    assert both_total == 1


def test_listing_sensors_runs_two_queries_whatever_the_page_size(session):
    session.add_all([make_sensor(1), make_sensor(2), make_sensor(3)])
    session.commit()
    session.expunge_all()
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(session.get_bind(), "before_cursor_execute", record)

    sensors, _ = SensorRepository(session).list_sensors(3, 0, None, None)

    # reading the type would raise here if it was not loaded already
    assert [sensor.sensor_type.name for sensor in sensors] == ["Temperature"] * 3
    assert len(statements) == 2


def test_serial_number_stays_taken_after_the_sensor_is_deleted(session):
    session.add(make_sensor(1, is_deleted=True))
    session.commit()
    repository = SensorRepository(session)

    assert repository.serial_number_taken("UG-1-1") is True
    assert repository.serial_number_taken("UG-1-1", exclude_id=1) is False
    assert repository.serial_number_taken("UG-1-2") is False
