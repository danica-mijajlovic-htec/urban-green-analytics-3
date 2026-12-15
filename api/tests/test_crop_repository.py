import pytest
from sqlalchemy import event

from api.data_access.crops import CropRepository
from api.models import Crop

pytestmark = pytest.mark.filterwarnings("ignore:Dialect sqlite")


def make_crop(crop_id, category_id=1, is_deleted=False):
    return Crop(
        id=crop_id,
        name=f"Crop {crop_id}",
        crop_category_id=category_id,
        description="Test crop",
        created_at=1,
        updated_at=1,
        is_deleted=is_deleted,
    )


def test_list_filters_by_category(session):
    session.add_all(
        [
            make_crop(1, category_id=1),
            make_crop(2, category_id=2),
            make_crop(3, category_id=2),
        ]
    )
    session.commit()

    repository = CropRepository(session)

    crops, total = repository.list_crops(10, 0, crop_category_id=2)

    assert [crop.id for crop in crops] == [2, 3]
    assert total == 2


def test_deleted_crops_are_hidden(session):
    session.add_all(
        [
            make_crop(1),
            make_crop(2, is_deleted=True),
            make_crop(3),
        ]
    )
    session.commit()

    repository = CropRepository(session)

    crops, total = repository.list_crops(10, 0, None)

    assert [crop.id for crop in crops] == [1, 3]
    assert total == 2
    assert repository.get_crop(2) is None


def test_deleted_crop_name_stays_taken(session):
    session.add(make_crop(1, is_deleted=True))
    session.commit()

    repository = CropRepository(session)

    assert repository.name_taken("Crop 1") is True
    assert repository.name_taken("Crop 1", exclude_id=1) is False
    assert repository.name_taken("Crop 2") is False


def test_listing_crops_runs_two_queries(session):
    session.add_all([make_crop(1), make_crop(2), make_crop(3)])
    session.commit()
    session.expunge_all()

    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(session.get_bind(), "before_cursor_execute", record)

    try:
        crops, total = CropRepository(session).list_crops(3, 0, None)

        assert [crop.crop_category.name for crop in crops] == ["Herbs"] * 3
        assert total == 3
        assert len(statements) == 2
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", record)
