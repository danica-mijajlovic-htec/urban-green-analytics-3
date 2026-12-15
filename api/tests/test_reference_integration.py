import os

import pytest
from sqlalchemy import create_engine, select

from api.data_access.models.reference import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    SensorType,
)
from api.data_access.reference import ReferenceRepository
from api.db import OperationalSession


@pytest.fixture
def db_session():
    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_engine(database_url)

    try:
        with OperationalSession(bind=engine) as session:
            try:
                yield session
            finally:
                session.rollback()
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("model", "method"),
    [
        (City, "list_cities"),
        (InfrastructureType, "list_infrastructure_types"),
        (GrowingSystemType, "list_growing_system_types"),
        (SensorType, "list_sensor_types"),
        (CropCategory, "list_crop_categories"),
    ],
)
def test_reference_soft_delete(db_session, model, method):
    repository = ReferenceRepository(db_session)
    fetch = getattr(repository, method)

    _, total_before = fetch(100, 0)

    assert total_before > 0

    row = db_session.scalars(select(model).order_by(model.id).limit(1)).one()

    row_id = row.id
    row.is_deleted = True

    db_session.flush()

    items, total_after = fetch(100, 0)

    assert total_after == total_before - 1
    assert row_id not in {item.id for item in items}

    statement = select(model).where(model.id == row_id)

    assert db_session.scalars(statement).one_or_none() is None

    deleted = db_session.scalars(
        statement.execution_options(include_deleted=True)
    ).one()

    assert deleted.is_deleted is True

    db_session.rollback()

    _, restored_total = fetch(100, 0)

    assert restored_total == total_before
