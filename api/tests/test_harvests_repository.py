from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.data_access.harvests import HarvestRepository
from api.models import Base, Crop, Harvest, QualityGrade


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        crop = Crop(
            id=1,
            name="Basil",
            crop_category_id=1,
            description="Test crop",
            created_at=1,
            updated_at=1,
            is_deleted=False,
        )
        deleted_crop = Crop(
            id=2,
            name="Deleted Basil",
            crop_category_id=1,
            description="Deleted test crop",
            created_at=1,
            updated_at=1,
            is_deleted=True,
        )
        grade = QualityGrade(
            id=1,
            name="A",
            description="Test grade",
            created_at=1,
            updated_at=1,
            is_deleted=False,
        )
        session.add_all([crop, deleted_crop, grade])
        session.flush()

        session.add_all(
            [
                Harvest(
                    id=1,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("10.00"),
                    harvested_at=200,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                Harvest(
                    id=2,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("20.00"),
                    harvested_at=100,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                Harvest(
                    id=3,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("30.00"),
                    harvested_at=150,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                Harvest(
                    id=4,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("40.00"),
                    harvested_at=100,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                Harvest(
                    id=5,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("50.00"),
                    harvested_at=201,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                Harvest(
                    id=6,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("60.00"),
                    harvested_at=175,
                    created_at=1,
                    updated_at=1,
                    is_deleted=True,
                ),
                Harvest(
                    id=7,
                    farm_id=1,
                    crop_id=2,
                    quality_grade_id=1,
                    weight_kg=Decimal("70.00"),
                    harvested_at=175,
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
            ]
        )
        session.commit()

        yield HarvestRepository(session)

    engine.dispose()


def test_list_harvests_uses_inclusive_range_and_correct_order(repository):
    harvests, total = repository.list_harvests(
        limit=10,
        offset=0,
        farm_id=None,
        crop_id=None,
        quality_grade_id=None,
        harvested_from=100,
        harvested_to=200,
        sort_by="harvested_at",
        descending=False,
    )

    assert total == 5
    assert [harvest.id for harvest in harvests] == [2, 4, 3, 7, 1]
    assert [harvest.harvested_at for harvest in harvests] == [100, 100, 150, 175, 200]


def test_list_harvests_uses_descending_order(repository):
    harvests, total = repository.list_harvests(
        limit=10,
        offset=0,
        farm_id=None,
        crop_id=None,
        quality_grade_id=None,
        harvested_from=100,
        harvested_to=200,
        sort_by="harvested_at",
        descending=True,
    )

    assert total == 5
    assert [harvest.id for harvest in harvests] == [1, 7, 3, 4, 2]


def test_list_harvests_handles_deleted_records(repository):
    harvests, total = repository.list_harvests(
        limit=10,
        offset=0,
        farm_id=None,
        crop_id=None,
        quality_grade_id=None,
        harvested_from=100,
        harvested_to=200,
        sort_by="harvested_at",
        descending=False,
    )

    assert total == 5
    assert 6 not in [harvest.id for harvest in harvests]

    harvest_with_deleted_crop = next(harvest for harvest in harvests if harvest.id == 7)

    assert harvest_with_deleted_crop.crop.id == 2
    assert harvest_with_deleted_crop.crop.is_deleted is True
