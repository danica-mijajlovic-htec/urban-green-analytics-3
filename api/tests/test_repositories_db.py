import os

import pytest
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

import api.db  # noqa: F401  (registers the soft-delete filter)
from api.data_access.crops import CropRepository
from api.data_access.farms import FarmRepository
from api.data_access.reference import ReferenceRepository
from api.data_access.sensors import SensorRepository
from api.models import City, Crop, Farm, Sensor
from api.pagination import PageParams
from api.schemas.crops import CropFilters
from api.schemas.farms import FarmFilters
from api.schemas.sensors import SensorFilters

DATABASE_URL = os.getenv("API_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    DATABASE_URL is None, reason="API_TEST_DATABASE_URL is not set"
)

ALL = PageParams(limit=100, offset=0)


@pytest.fixture
def session():
    engine = create_engine(DATABASE_URL)
    with engine.connect() as connection:
        outer = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()
    engine.dispose()


def _farm_with_sensors(session: Session) -> Farm:
    return session.scalars(select(Farm).join(Sensor, Sensor.farm_id == Farm.id)).first()


def test_deleted_farm_is_hidden_everywhere(session):
    repo = FarmRepository(session)
    farm = _farm_with_sensors(session)
    farm_id, name = farm.id, farm.name
    _, total_before = repo.list(FarmFilters(), ALL)

    repo.mark_deleted(farm_id)
    repo.commit()
    session.expire_all()

    farms, total_after = repo.list(FarmFilters(), ALL)
    assert repo.get(farm_id) is None
    assert farm_id not in [f.id for f in farms]
    assert total_after == total_before - 1
    assert repo.name_taken(name) is True


def test_deleting_a_farm_hides_its_sensors(session):
    farms = FarmRepository(session)
    sensors = SensorRepository(session)
    farm = _farm_with_sensors(session)
    farm_id = farm.id
    sensor_id = sensors.list(SensorFilters(farm_id=farm_id), ALL)[0][0].id

    farms.mark_deleted(farm_id)
    farms.mark_sensors_deleted(farm_id)
    farms.commit()
    session.expire_all()

    assert sensors.list(SensorFilters(farm_id=farm_id), ALL) == ([], 0)
    assert sensors.get(sensor_id) is None


def test_soft_delete_updates_updated_at_but_not_created_at(session):
    repo = FarmRepository(session)
    farm = _farm_with_sensors(session)
    farm_id = farm.id
    created_before, updated_before = farm.created_at, farm.updated_at

    repo.mark_deleted(farm_id)
    repo.commit()

    row = session.scalars(
        select(Farm).where(Farm.id == farm_id).execution_options(include_deleted=True)
    ).one()
    assert row.is_deleted is True
    assert row.created_at == created_before
    assert row.updated_at > updated_before


def test_deleted_sensor_is_hidden(session):
    repo = SensorRepository(session)
    sensors, total_before = repo.list(SensorFilters(), PageParams(limit=1, offset=0))
    sensor_id = sensors[0].id

    repo.mark_deleted(sensor_id)
    repo.commit()
    session.expire_all()

    assert repo.get(sensor_id) is None
    assert repo.list(SensorFilters(), PageParams(limit=1, offset=0))[1] == (
        total_before - 1
    )


def test_deleted_crop_is_hidden(session):
    repo = CropRepository(session)
    crops, total_before = repo.list(CropFilters(), ALL)
    crop_id = crops[0].id

    repo.mark_deleted(crop_id)
    repo.commit()
    session.expire_all()

    crops_after, total_after = repo.list(CropFilters(), ALL)
    assert repo.get(crop_id) is None
    assert crop_id not in [c.id for c in crops_after]
    assert total_after == total_before - 1


def test_deleted_reference_value_is_hidden(session):
    repo = ReferenceRepository(session)
    cities, total_before = repo.list(City, ALL)
    city_id = cities[0].id

    session.execute(update(City).where(City.id == city_id).values(is_deleted=True))
    session.expire_all()

    cities_after, total_after = repo.list(City, ALL)
    assert city_id not in [c.id for c in cities_after]
    assert total_after == total_before - 1


def test_deleted_crop_category_blocks_new_crops(session):
    repo = CropRepository(session)
    crop = session.scalars(select(Crop)).first()
    category = type(crop.crop_category)
    category_id = crop.crop_category_id

    session.execute(
        update(category).where(category.id == category_id).values(is_deleted=True)
    )
    session.expire_all()

    assert repo.reference_exists("crop_category", category_id) is False


def test_deleted_farm_blocks_new_sensors(session):
    farm_id = _farm_with_sensors(session).id

    FarmRepository(session).mark_deleted(farm_id)
    session.expire_all()

    assert SensorRepository(session).reference_exists("farm", farm_id) is False
