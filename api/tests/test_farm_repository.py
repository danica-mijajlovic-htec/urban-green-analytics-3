import pytest
from sqlalchemy import event, select

from api.data_access.farms import FarmRepository
from api.models import Farm, Sensor

# SQLite stores numeric columns as floats and warns about it
pytestmark = pytest.mark.filterwarnings("ignore:Dialect sqlite")


def make_farm(farm_id):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.4,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        created_at=1,
        updated_at=1,
    )


def make_sensor(sensor_id, farm_id, is_deleted=False, updated_at=1):
    return Sensor(
        id=sensor_id,
        farm_id=farm_id,
        sensor_type_id=1,
        serial_number=f"UG-{farm_id}-{sensor_id}",
        created_at=1,
        updated_at=updated_at,
        is_deleted=is_deleted,
    )


def test_listing_farms_runs_two_queries_whatever_the_page_size(session):
    session.add_all([make_farm(1), make_farm(2), make_farm(3)])
    session.commit()
    session.expunge_all()
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(session.get_bind(), "before_cursor_execute", record)

    farms, total = FarmRepository(session).list_farms(limit=3, offset=0, city_id=None)

    # accessing related rows would fail if they weren't already loaded
    assert [farm.city.name for farm in farms] == ["Berlin"] * 3
    assert [farm.infrastructure_type.name for farm in farms] == ["Aeroponic"] * 3
    assert [farm.growing_system_type.name for farm in farms] == ["Vertical"] * 3
    assert total == 3
    assert len(statements) == 2


def test_deleting_a_farm_deletes_its_sensors_and_nothing_else(session):
    session.add_all(
        [
            make_farm(1),
            make_farm(2),
            make_sensor(1, farm_id=1),
            make_sensor(2, farm_id=1, is_deleted=True, updated_at=5),
            make_sensor(3, farm_id=2),
        ]
    )
    session.commit()

    FarmRepository(session).delete_farm(1, now=500)

    include_deleted = {"include_deleted": True}
    farms = session.execute(
        select(Farm.id, Farm.is_deleted, Farm.updated_at)
        .order_by(Farm.id)
        .execution_options(**include_deleted)
    ).all()
    sensors = session.execute(
        select(Sensor.id, Sensor.is_deleted, Sensor.updated_at)
        .order_by(Sensor.id)
        .execution_options(**include_deleted)
    ).all()
    assert [tuple(row) for row in farms] == [(1, True, 500), (2, False, 1)]
    assert [tuple(row) for row in sensors] == [
        (1, True, 500),
        (2, True, 5),
        (3, False, 1),
    ]
