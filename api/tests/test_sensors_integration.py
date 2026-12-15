import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select

from api.data_access.models.farm import Farm
from api.data_access.models.reference import SensorType
from api.data_access.models.sensor import Sensor
from api.data_access.sensors import SensorRepository
from api.db import OperationalSession
from api.errors import ApplicationError, ErrorCode
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorPatch,
)
from api.services import sensors


@pytest.fixture
def sensor_session():
    url = os.getenv("TEST_DATABASE_URL")

    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_engine(url)

    try:
        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                with OperationalSession(
                    bind=connection,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    yield session
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def create_data(sensor_session):
    def first_id(model):
        statement = select(model.id).order_by(model.id).limit(1)
        return sensor_session.scalars(statement).one()

    return SensorCreate(
        farm_id=first_id(Farm),
        sensor_type_id=first_id(SensorType),
        serial_number=f"TEST-{uuid4().hex}",
    )


def test_real_sensor_lifecycle(sensor_session, create_data):
    repository = SensorRepository(sensor_session)

    created = sensors.create_sensor(repository, create_data)

    assert created.created_at == created.updated_at
    assert created.farm_id == create_data.farm_id

    sensor_id = created.id

    fetched = sensors.get_sensor(repository, sensor_id)

    assert fetched.serial_number == create_data.serial_number
    assert fetched.farm is not None
    assert fetched.sensor_type is not None

    filters = SensorFilters(
        farm_id=create_data.farm_id,
        sensor_type_id=create_data.sensor_type_id,
        serial_number=create_data.serial_number,
    )

    page = sensors.list_sensors(repository, filters)

    assert page.total == 1
    assert page.items[0].id == sensor_id

    new_serial = f"UPDATED-{uuid4().hex}"

    updated = sensors.update_sensor(
        repository,
        sensor_id,
        SensorPatch(serial_number=new_serial),
    )

    assert updated.serial_number == new_serial
    assert updated.farm_id == created.farm_id
    assert updated.created_at == created.created_at
    assert updated.updated_at > created.updated_at

    sensors.delete_sensor(repository, sensor_id)

    assert repository.get_sensor(sensor_id) is None

    with pytest.raises(ApplicationError) as exc:
        sensors.get_sensor(repository, sensor_id)

    assert exc.value.code == ErrorCode.RESOURCE_NOT_FOUND

    page = sensors.list_sensors(
        repository,
        SensorFilters(serial_number=new_serial),
    )

    assert page.total == 0
    assert page.items == []

    statement = (
        select(Sensor)
        .where(Sensor.id == sensor_id)
        .execution_options(include_deleted=True)
    )

    deleted = sensor_session.scalars(statement).one()

    assert deleted.is_deleted is True
    assert deleted.created_at == created.created_at
    assert deleted.updated_at > updated.updated_at

    duplicate = create_data.model_copy(update={"serial_number": new_serial})

    with pytest.raises(ApplicationError) as exc:
        sensors.create_sensor(repository, duplicate)

    assert exc.value.code == ErrorCode.DUPLICATE_RESOURCE


def test_deleted_farm_cannot_receive_sensor(sensor_session, create_data):
    repository = SensorRepository(sensor_session)

    farm = sensor_session.scalars(
        select(Farm).where(Farm.id == create_data.farm_id)
    ).one()

    farm.is_deleted = True
    sensor_session.flush()

    assert not repository.farm_exists(create_data.farm_id)

    with pytest.raises(ApplicationError) as exc:
        sensors.create_sensor(repository, create_data)

    assert exc.value.code == ErrorCode.INVALID_REFERENCE


def test_deleted_sensor_type_cannot_be_used(sensor_session, create_data):
    repository = SensorRepository(sensor_session)

    sensor_type = sensor_session.scalars(
        select(SensorType).where(SensorType.id == create_data.sensor_type_id)
    ).one()

    sensor_type.is_deleted = True
    sensor_session.flush()

    with pytest.raises(ApplicationError) as exc:
        sensors.create_sensor(repository, create_data)

    assert exc.value.code == ErrorCode.INVALID_REFERENCE


def test_duplicate_active_sensor(sensor_session, create_data):
    repository = SensorRepository(sensor_session)

    sensors.create_sensor(repository, create_data)

    with pytest.raises(ApplicationError) as exc:
        sensors.create_sensor(repository, create_data)

    assert exc.value.code == ErrorCode.DUPLICATE_RESOURCE
