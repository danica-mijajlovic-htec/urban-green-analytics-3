from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.harvests import HarvestRepository
from api.exceptions import NotFoundError, UnprocessableError
from api.models import Base, Crop, Farm, Harvest, QualityGrade
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestUpdate,
)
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
def repository():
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
            yield HarvestRepository(session)
    finally:
        engine.dispose()


@pytest.fixture
def service(repository):
    return HarvestService(
        repository,
        clock=lambda: 2000,
        farm_scope=None,
    )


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


OPERATOR_SCOPE = frozenset({3})


@pytest.fixture
def scoped_repository(repository):
    session = repository.session

    session.add_all(
        [
            farm(3),
            farm(4),
        ]
    )

    session.flush()

    session.add_all(
        [
            harvest(7, farm_id=3, harvested_at=250),
            harvest(8, farm_id=4, harvested_at=260),
            harvest(9, farm_id=3, harvested_at=350),
        ]
    )

    session.commit()

    return repository


@pytest.fixture
def operator_service(scoped_repository):
    return HarvestService(
        scoped_repository,
        clock=lambda: 2000,
        farm_scope=OPERATOR_SCOPE,
    )


def test_operator_list_contains_only_assigned_farm(operator_service):
    page = operator_service.list_harvests(HarvestFilters())

    assert ids(page) == [9, 7]
    assert page.total == 2


@pytest.mark.parametrize(
    ("farm_id", "expected"),
    [
        (3, [9, 7]),
        (4, []),
    ],
)
def test_harvest_filter_cannot_bypass_scope(
    operator_service,
    farm_id,
    expected,
):
    page = operator_service.list_harvests(HarvestFilters(farm_id=farm_id))

    assert ids(page) == expected
    assert page.total == len(expected)


def test_harvest_scope_is_applied_before_pagination(operator_service):
    page = operator_service.list_harvests(HarvestFilters(limit=1, offset=1))

    assert ids(page) == [7]
    assert page.total == 2


def test_operator_can_read_own_harvest(operator_service):
    result = operator_service.get_harvest(7)

    assert result.id == 7
    assert result.farm.id == 3


@pytest.mark.parametrize("harvest_id", [8, 999])
def test_unavailable_harvest_returns_not_found(
    operator_service,
    harvest_id,
):
    with pytest.raises(NotFoundError):
        operator_service.get_harvest(harvest_id)


def test_operator_can_create_harvest_on_own_farm(operator_service):
    result = operator_service.create_harvest(
        HarvestCreate(
            farm_id=3,
            crop_id=1,
            quality_grade_id=1,
            weight_kg=Decimal("15.00"),
            harvested_at=1000,
        )
    )

    assert result.farm.id == 3
    assert result.weight_kg == Decimal("15.00")
    assert result.created_at == 2000


@pytest.mark.parametrize("farm_id", [4, 999])
def test_operator_cannot_create_harvest_outside_scope(
    operator_service,
    farm_id,
):
    with pytest.raises(UnprocessableError):
        operator_service.create_harvest(
            HarvestCreate(
                farm_id=farm_id,
                crop_id=1,
                quality_grade_id=1,
                weight_kg=Decimal("15.00"),
                harvested_at=1000,
            )
        )


def test_operator_can_update_own_harvest(operator_service):
    result = operator_service.update_harvest(
        7,
        HarvestUpdate(weight_kg=Decimal("20.00")),
    )

    assert result.weight_kg == Decimal("20.00")
    assert result.farm.id == 3


def test_operator_cannot_update_other_harvest(
    operator_service,
    scoped_repository,
):
    with pytest.raises(NotFoundError):
        operator_service.update_harvest(
            8,
            HarvestUpdate(weight_kg=Decimal("20.00")),
        )

    unchanged = scoped_repository.get_harvest(
        8,
        farm_scope=None,
    )

    assert unchanged is not None
    assert unchanged.weight_kg == Decimal("10.00")


def test_operator_cannot_move_harvest_to_another_farm(
    operator_service,
    scoped_repository,
):
    with pytest.raises(UnprocessableError):
        operator_service.update_harvest(
            7,
            HarvestUpdate(farm_id=4),
        )

    unchanged = scoped_repository.get_harvest(
        7,
        farm_scope=None,
    )

    assert unchanged is not None
    assert unchanged.farm_id == 3


def test_operator_can_delete_own_harvest(
    operator_service,
    scoped_repository,
):
    operator_service.delete_harvest(7)

    assert (
        scoped_repository.get_harvest(
            7,
            farm_scope=None,
        )
        is None
    )


def test_operator_cannot_delete_other_harvest(
    operator_service,
    scoped_repository,
):
    with pytest.raises(NotFoundError):
        operator_service.delete_harvest(8)

    unchanged = scoped_repository.get_harvest(
        8,
        farm_scope=None,
    )

    assert unchanged is not None
    assert unchanged.is_deleted is False


def test_repository_rejects_out_of_scope_destination(
    scoped_repository,
):
    created = scoped_repository.add_harvest(
        {
            "farm_id": 4,
            "crop_id": 1,
            "quality_grade_id": 1,
            "weight_kg": Decimal("20.00"),
            "harvested_at": 1000,
            "created_at": 2000,
            "updated_at": 2000,
        },
        farm_scope=OPERATOR_SCOPE,
    )

    assert created is None

    updated = scoped_repository.update_harvest(
        7,
        {"farm_id": 4, "updated_at": 2000},
        farm_scope=OPERATOR_SCOPE,
    )

    assert updated is None

    unchanged = scoped_repository.get_harvest(
        7,
        farm_scope=None,
    )

    assert unchanged is not None
    assert unchanged.farm_id == 3


def test_repository_rechecks_scope_when_harvest_changes_farm(
    scoped_repository,
):
    original = scoped_repository.get_harvest(
        7,
        farm_scope=OPERATOR_SCOPE,
    )

    assert original is not None

    moved = scoped_repository.update_harvest(
        7,
        {"farm_id": 4, "updated_at": 2000},
        farm_scope=None,
    )

    assert moved is not None
    assert moved.farm_id == 4

    updated = scoped_repository.update_harvest(
        7,
        {
            "weight_kg": Decimal("99.00"),
            "updated_at": 2001,
        },
        farm_scope=OPERATOR_SCOPE,
    )

    deleted = scoped_repository.soft_delete_harvest(
        7,
        now=2001,
        farm_scope=OPERATOR_SCOPE,
    )

    assert updated is None
    assert deleted is False

    current = scoped_repository.get_harvest(
        7,
        farm_scope=None,
    )

    assert current is not None
    assert current.farm_id == 4
    assert current.weight_kg == Decimal("10.00")
    assert current.is_deleted is False


def test_assigned_deleted_farm_keeps_historical_harvests(repository):
    service = HarvestService(
        repository,
        clock=lambda: 2000,
        farm_scope=frozenset({2}),
    )

    page = service.list_harvests(HarvestFilters())

    assert ids(page) == [5]
    assert page.total == 1
    assert page.items[0].farm.deleted is True
