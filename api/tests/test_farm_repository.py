"""Run the real farm repository against in-memory SQLite."""

from collections.abc import Iterator
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from api.data_access.farm import FarmRepository
from api.data_access.models import (
    Base,
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Sensor,
    SensorType,
)

pytestmark = pytest.mark.filterwarnings("ignore:Dialect sqlite")


@pytest.fixture
def engine() -> Iterator[Engine]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def add_two_farms_with_sensors(engine: Engine) -> int:
    with Session(engine) as session:
        city = City(name="Berlin", region="Berlin", country="Germany")
        infrastructure = InfrastructureType(name="Greenhouse", description="-")
        growing_system = GrowingSystemType(name="Hydroponics", description="-")
        sensor_type = SensorType(
            name="Temperature",
            description="-",
            unit="C",
            normal_min=Decimal(0),
            normal_max=Decimal(40),
        )

        def farm(name: str) -> Farm:
            return Farm(
                name=name,
                street_address="Main Street 1",
                city=city,
                latitude=Decimal("52.5"),
                longitude=Decimal("13.4"),
                infrastructure_type=infrastructure,
                growing_system_type=growing_system,
                floor_area_sq_m=100,
                growing_beds=10,
            )

        farm_one, farm_two = farm("Farm One"), farm("Farm Two")
        session.add_all(
            [
                Sensor(farm=farm_one, sensor_type=sensor_type, serial_number="A-1"),
                Sensor(farm=farm_one, sensor_type=sensor_type, serial_number="A-2"),
                Sensor(
                    farm=farm_one,
                    sensor_type=sensor_type,
                    serial_number="A-OLD",
                    is_deleted=True,
                ),
                Sensor(farm=farm_two, sensor_type=sensor_type, serial_number="B-1"),
            ]
        )
        session.commit()
        return farm_one.id


def test_deleting_a_farm_soft_deletes_its_sensors(engine: Engine) -> None:
    farm_id = add_two_farms_with_sensors(engine)

    with Session(engine) as session:
        repository = FarmRepository(session)
        repository.delete_farm(repository.get_farm(farm_id))

    with Session(engine) as session:
        rows = session.execute(
            select(Sensor.serial_number, Sensor.is_deleted).execution_options(
                include_deleted=True
            )
        ).all()
        assert dict(rows) == {
            "A-1": True,
            "A-2": True,
            "A-OLD": True,
            "B-1": False,
        }
        assert session.scalars(select(Sensor.serial_number)).all() == ["B-1"]
        assert FarmRepository(session).get_farm(farm_id) is None
