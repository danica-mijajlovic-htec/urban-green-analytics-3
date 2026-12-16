import itertools
from decimal import Decimal

import pytest

from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestUpdate,
)
from api.services.harvests import HarvestService
from api.tests.fake_harvest_store import FakeHarvestStore

NEW_HARVEST = HarvestCreate(
    farm_id=1,
    crop_id=1,
    quality_grade_id=1,
    weight_kg=Decimal("25.50"),
    harvested_at=100,
)


@pytest.fixture
def store() -> FakeHarvestStore:
    return FakeHarvestStore()


@pytest.fixture
def service(store: FakeHarvestStore) -> HarvestService:
    ticks = itertools.count(1000, 100)
    return HarvestService(store, clock=lambda: next(ticks))


def test_create_sets_system_timestamps(service):
    harvest = service.create_harvest(NEW_HARVEST)

    assert harvest.harvested_at == 100
    assert harvest.created_at == 1000
    assert harvest.updated_at == 1000


def test_get_harvest(service):
    created = service.create_harvest(NEW_HARVEST)
    result = service.get_harvest(created.id)

    assert result == created


def test_update_preserves_created_at(service):
    harvest = service.create_harvest(NEW_HARVEST)

    updated = service.update_harvest(
        harvest.id,
        HarvestUpdate(weight_kg=Decimal("30.25")),
    )

    assert updated.weight_kg == 30.25
    assert updated.created_at == 1000
    assert updated.updated_at == 1100
    assert updated.harvested_at == 100


def test_update_keeps_unsent_fields(service):
    harvest = service.create_harvest(NEW_HARVEST)

    updated = service.update_harvest(
        harvest.id,
        HarvestUpdate(farm_id=2),
    )

    assert updated.farm.id == 2
    assert updated.crop.id == harvest.crop.id
    assert updated.quality_grade.id == harvest.quality_grade.id
    assert updated.weight_kg == harvest.weight_kg
    assert updated.harvested_at == harvest.harvested_at


def test_update_accepts_valid_harvest_time(service):
    harvest = service.create_harvest(NEW_HARVEST)

    updated = service.update_harvest(
        harvest.id,
        HarvestUpdate(harvested_at=500),
    )

    assert updated.harvested_at == 500
    assert updated.created_at == 1000


def test_create_rejects_future_harvest(service):
    data = HarvestCreate(
        **{
            **NEW_HARVEST.model_dump(),
            "harvested_at": 2000,
        }
    )

    with pytest.raises(UnprocessableError):
        service.create_harvest(data)


def test_create_accepts_current_harvest_time(service):
    data = HarvestCreate(
        **{
            **NEW_HARVEST.model_dump(),
            "harvested_at": 1000,
        }
    )

    harvest = service.create_harvest(data)

    assert harvest.harvested_at == harvest.created_at


def test_update_rejects_future_harvest(service):
    harvest = service.create_harvest(NEW_HARVEST)

    with pytest.raises(UnprocessableError):
        service.update_harvest(
            harvest.id,
            HarvestUpdate(harvested_at=2000),
        )


def test_update_rejects_time_after_original_creation(service):
    harvest = service.create_harvest(NEW_HARVEST)

    with pytest.raises(UnprocessableError):
        service.update_harvest(
            harvest.id,
            HarvestUpdate(harvested_at=1050),
        )


@pytest.mark.parametrize(
    "field",
    ["farm_id", "crop_id", "quality_grade_id"],
)
def test_create_rejects_unknown_reference(service, field):
    data = HarvestCreate(
        **{
            **NEW_HARVEST.model_dump(),
            field: 999,
        }
    )

    with pytest.raises(UnprocessableError):
        service.create_harvest(data)


@pytest.mark.parametrize(
    "field",
    ["farm_id", "crop_id", "quality_grade_id"],
)
def test_update_rejects_unknown_reference(service, field):
    harvest = service.create_harvest(NEW_HARVEST)

    with pytest.raises(UnprocessableError):
        service.update_harvest(
            harvest.id,
            HarvestUpdate(**{field: 999}),
        )


def test_delete_marks_harvest_as_deleted(service, store):
    harvest = service.create_harvest(NEW_HARVEST)

    service.delete_harvest(harvest.id)

    assert store.harvests[harvest.id].is_deleted is True
    assert store.harvests[harvest.id].updated_at == 1100
    assert store.harvests[harvest.id].created_at == 1000

    with pytest.raises(NotFoundError):
        service.get_harvest(harvest.id)


def test_get_unknown_harvest(service):
    with pytest.raises(NotFoundError):
        service.get_harvest(999)


def test_update_unknown_harvest(service):
    with pytest.raises(NotFoundError):
        service.update_harvest(
            999,
            HarvestUpdate(weight_kg=10),
        )


def test_delete_unknown_harvest(service):
    with pytest.raises(NotFoundError):
        service.delete_harvest(999)


def test_update_returns_404_if_harvest_disappears(service, store, monkeypatch):
    harvest = service.create_harvest(NEW_HARVEST)

    monkeypatch.setattr(
        store,
        "update_harvest",
        lambda harvest_id, values: None,
    )

    with pytest.raises(NotFoundError):
        service.update_harvest(
            harvest.id,
            HarvestUpdate(weight_kg=10),
        )


def test_list_passes_filters_to_repository(service, store):
    harvest = service.create_harvest(NEW_HARVEST)

    filters = HarvestFilters(
        farm_id=1,
        crop_id=1,
        quality_grade_id=1,
        harvested_from=50,
        harvested_to=200,
        sort_by="weight_kg",
        sort_order="asc",
        limit=10,
        offset=0,
    )

    page = service.list_harvests(filters)

    assert store.last_list_params == filters.model_dump()
    assert page.items == [harvest]
    assert page.total == 1
    assert page.limit == 10
    assert page.offset == 0
