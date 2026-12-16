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
        grade = QualityGrade(
            id=1,
            name="A",
            description="Test grade",
            created_at=1,
            updated_at=1,
            is_deleted=False,
        )

        session.add_all([crop, grade])
        session.flush()

        session.add_all(
            [
                Harvest(
                    id=1,
                    farm_id=1,
                    crop_id=1,
                    quality_grade_id=1,
                    weight_kg=Decimal("10.00"),
                    harvested_at=99,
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
                    harvested_at=200,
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

    assert total == 3
    assert [harvest.id for harvest in harvests] == [2, 3, 4]
    assert [harvest.harvested_at for harvest in harvests] == [100, 150, 200]
