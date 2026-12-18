from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.authorization import EVERY_FARM, FarmScope
from api.data_access.harvests import HarvestRepository
from api.exceptions import ForbiddenError, NotFoundError, UnprocessableError
from api.models import Base, Crop, Farm, Harvest, QualityGrade
from api.schemas.harvests import HarvestCreate, HarvestFilters, HarvestUpdate
from api.services.harvests import HarvestService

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
                HarvestRepository(session, scope=EVERY_FARM),
                clock=lambda: 2000,
                writable=EVERY_FARM,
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


def scoped(
    service: HarvestService, *farm_ids: int, writable: FarmScope | None = None
) -> HarvestService:
    """The same data, seen by a caller who reads only `farm_ids` and
    writes `writable` (by default the same farms)."""
    scope = FarmScope(frozenset(farm_ids))
    repository = HarvestRepository(service.store.session, scope=scope)
    return HarvestService(repository, clock=lambda: 2000, writable=writable or scope)


def test_the_list_and_its_total_stay_inside_the_scope(service):
    page = scoped(service, 1).list_harvests(HarvestFilters())

    assert sorted(ids(page)) == [1, 2, 3, 4]
    assert page.total == 4


def test_a_farm_filter_outside_the_scope_looks_like_an_unknown_farm(service):
    other_farm = scoped(service, 1).list_harvests(HarvestFilters(farm_id=2))
    unknown_farm = scoped(service, 1).list_harvests(HarvestFilters(farm_id=999))

    assert (ids(other_farm), other_farm.total) == ([], 0)
    assert (ids(unknown_farm), unknown_farm.total) == ([], 0)


def test_a_harvest_outside_the_scope_is_not_found(service):
    with pytest.raises(NotFoundError):
        scoped(service, 1).get_harvest(5)

    assert scoped(service, 2).get_harvest(5).id == 5


def test_a_farm_outside_the_scope_does_not_exist_but_crops_still_do(service):
    inside = scoped(service, 1).store
    outside = scoped(service, 2).store

    assert inside.reference_exists("farm", 1) is True
    assert outside.reference_exists("farm", 1) is False
    assert outside.reference_exists("crop", 1) is True


def test_an_empty_scope_sees_nothing(service):
    page = scoped(service).list_harvests(HarvestFilters())

    assert (ids(page), page.total) == ([], 0)


NEW = {
    "farm_id": 1,
    "crop_id": 1,
    "quality_grade_id": 1,
    "weight_kg": 10,
    "harvested_at": 100,
}
READS_ONLY = FarmScope(frozenset())


def test_a_caller_who_only_reads_a_farm_may_not_change_its_harvests(service):
    reader = scoped(service, 1, writable=READS_ONLY)

    with pytest.raises(ForbiddenError):
        reader.update_harvest(1, HarvestUpdate(weight_kg=11))
    with pytest.raises(ForbiddenError):
        reader.delete_harvest(1)
    with pytest.raises(ForbiddenError):
        reader.create_harvest(HarvestCreate(**NEW))
    assert reader.get_harvest(1).id == 1


def test_a_caller_who_writes_a_farm_may_change_its_harvests(service):
    writer = scoped(service, 1)

    assert float(writer.update_harvest(1, HarvestUpdate(weight_kg=11)).weight_kg) == 11
    assert writer.create_harvest(HarvestCreate(**NEW)).farm.id == 1


def test_an_unknown_farm_is_422_before_any_403(service):
    with pytest.raises(UnprocessableError):
        scoped(service, 1, writable=READS_ONLY).create_harvest(
            HarvestCreate(**{**NEW, "farm_id": 999})
        )
