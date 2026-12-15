import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text

from api.data_access.crops import CropRepository
from api.data_access.models.crop import Crop
from api.data_access.models.reference import CropCategory
from api.db import OperationalSession
from api.errors import ApplicationError, ErrorCode
from api.schemas.crops import CropCreate, CropFilters, CropPatch
from api.services import crops


@pytest.fixture
def crop_session():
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
def create_data(crop_session):
    category_id = crop_session.scalars(
        select(CropCategory.id).order_by(CropCategory.id).limit(1)
    ).one()

    return CropCreate(
        name=f"Integration Crop {uuid4().hex}",
        crop_category_id=category_id,
        description="Integration test crop.",
    )


def test_real_crop_lifecycle(crop_session, create_data):
    repository = CropRepository(crop_session)

    created = crops.create_crop(repository, create_data)

    assert created.created_at == created.updated_at

    crop_id = created.id

    fetched = crops.get_crop(repository, crop_id)

    assert fetched.name == create_data.name
    assert fetched.crop_category is not None

    page = crops.list_crops(
        repository,
        CropFilters(
            name=create_data.name,
            crop_category_id=create_data.crop_category_id,
        ),
    )

    assert page.total == 1
    assert page.items[0].id == crop_id

    updated = crops.update_crop(
        repository,
        crop_id,
        CropPatch(description="Updated crop."),
    )

    assert updated.description == "Updated crop."
    assert updated.created_at == created.created_at
    assert updated.updated_at > created.updated_at

    crops.delete_crop(repository, crop_id)

    assert repository.get_crop(crop_id) is None

    page = crops.list_crops(
        repository,
        CropFilters(name=create_data.name),
    )

    assert page.total == 0
    assert page.items == []

    statement = (
        select(Crop).where(Crop.id == crop_id).execution_options(include_deleted=True)
    )

    deleted = crop_session.scalars(statement).one()

    assert deleted.is_deleted is True
    assert deleted.created_at == created.created_at
    assert deleted.updated_at > updated.updated_at

    with pytest.raises(ApplicationError) as exc:
        crops.create_crop(repository, create_data)

    assert exc.value.code == ErrorCode.DUPLICATE_RESOURCE


def test_deleted_crop_is_not_available(crop_session, create_data):
    repository = CropRepository(crop_session)

    created = crops.create_crop(repository, create_data)

    crops.delete_crop(repository, created.id)

    with pytest.raises(ApplicationError) as exc:
        crops.get_crop(repository, created.id)

    assert exc.value.code == ErrorCode.RESOURCE_NOT_FOUND

    with pytest.raises(ApplicationError) as exc:
        crops.update_crop(
            repository,
            created.id,
            CropPatch(name="Updated"),
        )

    assert exc.value.code == ErrorCode.RESOURCE_NOT_FOUND

    with pytest.raises(ApplicationError) as exc:
        crops.delete_crop(repository, created.id)

    assert exc.value.code == ErrorCode.RESOURCE_NOT_FOUND


def test_deleted_category_cannot_be_used(crop_session, create_data):
    repository = CropRepository(crop_session)

    category = crop_session.scalars(
        select(CropCategory).where(CropCategory.id == create_data.crop_category_id)
    ).one()

    category.is_deleted = True
    crop_session.flush()

    with pytest.raises(ApplicationError) as exc:
        crops.create_crop(repository, create_data)

    assert exc.value.code == ErrorCode.INVALID_REFERENCE


def test_duplicate_active_crop(crop_session, create_data):
    repository = CropRepository(crop_session)

    crops.create_crop(repository, create_data)

    with pytest.raises(ApplicationError) as exc:
        crops.create_crop(repository, create_data)

    assert exc.value.code == ErrorCode.DUPLICATE_RESOURCE


def test_crop_with_harvests_cannot_be_deleted(crop_session):
    repository = CropRepository(crop_session)

    statement = text(
        """
        SELECT h.crop_id
        FROM harvests AS h
        JOIN crops AS c ON c.id = h.crop_id
        WHERE h.is_deleted = false
          AND c.is_deleted = false
        ORDER BY h.id
        LIMIT 1
        """
    )

    crop_id = crop_session.execute(statement).scalar_one()

    assert repository.crop_has_harvests(crop_id)

    with pytest.raises(ApplicationError) as exc:
        crops.delete_crop(repository, crop_id)

    assert exc.value.code == ErrorCode.RESOURCE_IN_USE
    assert repository.get_crop(crop_id) is not None
