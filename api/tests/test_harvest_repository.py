from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.harvests import HarvestRepository
from api.models import Base, Crop, Farm, Harvest, QualityGrade
from api.schemas.harvests import HarvestFilters
from api.services.harvests import HarvestService
from api.tests.users import ADMIN

TIMES = {"created_at": 1000, "updated_at": 1000}


def farm(farm_id, is_deleted=False):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=is_deleted,
        **TIMES,
    )


def harvest(harvest_id, farm_id, harvested_at, is_deleted=False):
    return Harvest(
        id=harvest_id,
        farm_id=farm_id,
        crop_id=1,
        quality_grade_id=1,
        weight_kg=Decimal("10.00"),
        harvested_at=harvested_at,
        is_deleted=is_deleted,
        **TIMES,
    )


@pytest.fixture
def service():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    farm(1),
                    farm(2, is_deleted=True),
                    Crop(
                        id=1,
                        name="Basil",
                        crop_category_id=1,
                        description="Crop.",
                        is_deleted=False,
                        **TIMES,
                    ),
                    QualityGrade(
                        id=1,
                        name="A",
                        description="Grade.",
                        is_deleted=False,
                        **TIMES,
                    ),
                    harvest(1, farm_id=1, harvested_at=100),
                    harvest(2, farm_id=1, harvested_at=200),
                    harvest(3, farm_id=1, harvested_at=200),
                    harvest(4, farm_id=1, harvested_at=300),
                    harvest(5, farm_id=2, harvested_at=150),
                    harvest(6, farm_id=1, harvested_at=250, is_deleted=True),
                ]
            )
            session.commit()
            yield HarvestService(
                HarvestRepository(session), user=ADMIN, clock=lambda: 2000
            )
    finally:
        engine.dispose()


def ids(page):
    return [item.id for item in page.items]


def test_time_range_includes_both_ends_newest_first(service):
    page = service.list_harvests(
        HarvestFilters(farm_id=1, harvested_from=200, harvested_to=300)
    )

    # 2 and 3 share a time, so the higher id comes first.
    # 6 is in the range but deleted.
    assert ids(page) == [4, 3, 2]
    assert page.total == 3


def test_oldest_first_keeps_harvests_of_deleted_farms(service):
    page = service.list_harvests(HarvestFilters(sort="harvested_at"))

    assert ids(page) == [1, 5, 2, 3, 4]
    assert page.total == 5


def test_harvest_of_deleted_farm_loads_with_deleted_flag(service):
    harvest_read = service.get_harvest(5)

    assert harvest_read.farm.id == 2
    assert harvest_read.farm.name == "Farm 2"
    assert harvest_read.farm.deleted is True
    assert harvest_read.crop.deleted is False
