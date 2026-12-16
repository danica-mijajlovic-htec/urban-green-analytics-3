from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.data_access.harvests import HarvestRepository
from api.models import Base, Crop, Farm, Harvest, QualityGrade

STAMPS = {"created_at": 1000, "updated_at": 1000}


def farm(farm_id: int, name: str, *, deleted: bool = False) -> Farm:
    return Farm(
        id=farm_id,
        name=name,
        street_address="1 Green Street",
        city_id=1,
        latitude=Decimal("44.8"),
        longitude=Decimal("20.4"),
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=deleted,
        **STAMPS,
    )


def harvest(
    harvest_id: int,
    farm_id: int,
    weight: str,
    harvested_at: int,
    *,
    deleted: bool = False,
) -> Harvest:
    return Harvest(
        id=harvest_id,
        farm_id=farm_id,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=Decimal(weight),
        harvested_at=harvested_at,
        is_deleted=deleted,
        **STAMPS,
    )


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    farm(1, "UG Farm 001"),
                    farm(2, "UG Farm 002", deleted=True),
                    Crop(
                        id=1,
                        name="Basil",
                        crop_category_id=1,
                        description="Basil.",
                        is_deleted=False,
                        **STAMPS,
                    ),
                    QualityGrade(
                        id=1,
                        name="Grade A - Premium",
                        description="Best.",
                        is_deleted=False,
                        **STAMPS,
                    ),
                    harvest(1, 1, "10", 100),
                    harvest(2, 1, "30", 200),
                    harvest(3, 1, "20", 300),
                    harvest(4, 1, "30", 400),
                    harvest(5, 2, "5", 250),
                    harvest(6, 1, "50", 350, deleted=True),
                ]
            )
            session.commit()
            yield HarvestRepository(session)
    finally:
        engine.dispose()


def list_ids(repository: HarvestRepository, **filters) -> tuple[list[int], int]:
    values = {
        "limit": 50,
        "offset": 0,
        "farm_id": None,
        "crop_id": None,
        "quality_grade_id": None,
        "harvested_from": None,
        "harvested_to": None,
        "sort": "-harvested_at",
    }
    harvests, total = repository.list_harvests(**{**values, **filters})
    return [h.id for h in harvests], total


def test_default_order_is_newest_harvest_first_without_deleted(repository):
    assert list_ids(repository) == ([4, 3, 5, 2, 1], 5)


def test_oldest_harvest_first(repository):
    assert list_ids(repository, sort="harvested_at") == ([1, 2, 5, 3, 4], 5)


def test_time_range_includes_both_bounds(repository):
    ids, total = list_ids(
        repository, harvested_from=200, harvested_to=300, sort="harvested_at"
    )

    assert ids == [2, 5, 3]
    assert total == 3


def test_equal_weights_are_ordered_by_id(repository):
    assert list_ids(repository, sort="-weight_kg") == ([4, 2, 3, 1, 5], 5)
    assert list_ids(repository, sort="weight_kg") == ([5, 1, 3, 2, 4], 5)


def test_filter_by_farm(repository):
    assert list_ids(repository, farm_id=1) == ([4, 3, 2, 1], 4)


def test_page_and_total(repository):
    assert list_ids(repository, limit=2, offset=1) == ([3, 5], 5)


def test_harvest_of_a_deleted_farm_loads_with_its_farm(repository):
    loaded = repository.get_harvest(5)

    assert loaded.farm.name == "UG Farm 002"
    assert loaded.farm.is_deleted is True
    assert loaded.crop.name == "Basil"
    assert loaded.quality_grade.name == "Grade A - Premium"


def test_deleted_harvest_is_hidden(repository):
    assert repository.get_harvest(6) is None


def test_deleted_farm_does_not_exist_for_new_harvests(repository):
    assert repository.farm_exists(1) is True
    assert repository.farm_exists(2) is False
