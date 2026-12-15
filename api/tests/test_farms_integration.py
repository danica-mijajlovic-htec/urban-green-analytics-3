import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select

from api.data_access.farms import FarmRepository
from api.data_access.models.farm import Farm
from api.data_access.models.reference import (
    City,
    GrowingSystemType,
    InfrastructureType,
)
from api.data_access.models.sensor import Sensor
from api.db import OperationalSession
from api.errors import ApplicationError, ErrorCode
from api.schemas.farms import FarmCreate, FarmFilters, FarmPatch
from api.services import farms


@pytest.fixture
def farm_session():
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
def create_data(farm_session):
    def first_id(model):
        statement = select(model.id).order_by(model.id).limit(1)
        return farm_session.scalars(statement).one()

    return FarmCreate(
        name=f"Integration Farm {uuid4().hex}",
        street_address="Test Street 1",
        city_id=first_id(City),
        latitude="52.520000",
        longitude="13.405000",
        infrastructure_type_id=first_id(InfrastructureType),
        growing_system_type_id=first_id(GrowingSystemType),
        floor_area_sq_m=200,
        growing_beds=40,
    )


def test_real_farm_lifecycle(farm_session, create_data):
    repository = FarmRepository(farm_session)

    created = farms.create_farm(repository, create_data)

    assert created.created_at == created.updated_at

    farm_id = created.id

    fetched = farms.get_farm(repository, farm_id)

    assert fetched.name == create_data.name
    assert fetched.city is not None

    page = farms.list_farms(
        repository,
        FarmFilters(name=create_data.name),
    )

    assert page.total == 1
    assert page.items[0].id == farm_id

    updated = farms.update_farm(
        repository,
        farm_id,
        FarmPatch(growing_beds=50),
    )

    assert updated.growing_beds == 50
    assert updated.created_at == created.created_at
    assert updated.updated_at > created.updated_at

    farms.delete_farm(repository, farm_id)

    assert repository.get_farm(farm_id) is None

    page = farms.list_farms(
        repository,
        FarmFilters(name=create_data.name),
    )

    assert page.total == 0
    assert page.items == []

    statement = (
        select(Farm).where(Farm.id == farm_id).execution_options(include_deleted=True)
    )

    deleted = farm_session.scalars(statement).one()

    assert deleted.is_deleted is True
    assert deleted.updated_at > updated.updated_at
    assert deleted.created_at == created.created_at

    with pytest.raises(ApplicationError) as exc:
        farms.create_farm(repository, create_data)

    assert exc.value.code == ErrorCode.DUPLICATE_RESOURCE


def test_deleted_city_cannot_be_used(farm_session, create_data):
    repository = FarmRepository(farm_session)

    city = farm_session.scalars(
        select(City).where(City.id == create_data.city_id)
    ).one()

    city.is_deleted = True
    farm_session.flush()

    with pytest.raises(ApplicationError) as exc:
        farms.create_farm(repository, create_data)

    assert exc.value.code == ErrorCode.INVALID_REFERENCE


def test_farm_with_active_sensors_cannot_be_deleted(farm_session):
    repository = FarmRepository(farm_session)

    farm_id = farm_session.scalars(select(Sensor.farm_id).limit(1)).one()

    with pytest.raises(ApplicationError) as exc:
        farms.delete_farm(repository, farm_id)

    assert exc.value.code == ErrorCode.RESOURCE_IN_USE
    assert repository.get_farm(farm_id) is not None
