import itertools

import pytest

from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import HarvestCreate, HarvestFilters, HarvestUpdate
from api.services.harvests import HarvestService
from api.tests.fake_harvest_store import FakeHarvestStore


def new_harvest(**changes) -> HarvestCreate:
    values = {
        "farm_id": 35,
        "crop_id": 3,
        "quality_grade_id": 1,
        "weight_kg": 302.6,
        "harvested_at": 50,
    }
    return HarvestCreate(**{**values, **changes})


@pytest.fixture
def store() -> FakeHarvestStore:
    return FakeHarvestStore()


@pytest.fixture
def service(store: FakeHarvestStore) -> HarvestService:
    ticks = itertools.count(100, 100)  # 100, 200, 300, ...
    return HarvestService(store, clock=lambda: next(ticks))


def test_create_sets_both_timestamps_and_references(service):
    harvest = service.create_harvest(new_harvest())

    assert harvest.created_at == harvest.updated_at == 100
    assert harvest.farm.name == "UG Farm 035"
    assert harvest.crop.name == "Basil"
    assert harvest.quality_grade.name == "Grade A - Premium"
    assert harvest.weight_kg == 302.6


def test_harvest_may_happen_exactly_now(service):
    harvest = service.create_harvest(new_harvest(harvested_at=100))

    assert harvest.harvested_at == 100


def test_harvest_in_the_future_is_rejected(service, store):
    with pytest.raises(UnprocessableError) as error:
        service.create_harvest(new_harvest(harvested_at=101))

    assert error.value.details[0]["field"] == "body.harvested_at"
    assert store.harvests == {}


@pytest.mark.parametrize("field", ["farm_id", "crop_id", "quality_grade_id"])
def test_unknown_reference_is_rejected(service, store, field):
    with pytest.raises(UnprocessableError) as error:
        service.create_harvest(new_harvest(**{field: 99}))

    assert error.value.details[0]["field"] == f"body.{field}"
    assert store.harvests == {}


def test_update_changes_updated_at_but_not_created_at(service):
    harvest = service.create_harvest(new_harvest())

    updated = service.update_harvest(harvest.id, HarvestUpdate(weight_kg=310))

    assert updated.weight_kg == 310
    assert updated.created_at == 100
    assert updated.updated_at == 200


def test_update_keeps_fields_that_were_not_sent(service):
    harvest = service.create_harvest(new_harvest())

    updated = service.update_harvest(harvest.id, HarvestUpdate(quality_grade_id=2))

    assert updated.quality_grade.name == "Grade B - Standard"
    assert updated.weight_kg == 302.6
    assert updated.harvested_at == 50


def test_update_may_move_harvest_up_to_the_logging_time(service):
    harvest = service.create_harvest(new_harvest())

    updated = service.update_harvest(harvest.id, HarvestUpdate(harvested_at=100))

    assert updated.harvested_at == 100


def test_update_may_not_move_harvest_after_the_logging_time(service):
    harvest = service.create_harvest(new_harvest())

    with pytest.raises(UnprocessableError) as error:
        service.update_harvest(harvest.id, HarvestUpdate(harvested_at=101))

    assert error.value.details[0]["field"] == "body.harvested_at"


def test_update_with_unknown_grade_is_rejected(service):
    harvest = service.create_harvest(new_harvest())

    with pytest.raises(UnprocessableError):
        service.update_harvest(harvest.id, HarvestUpdate(quality_grade_id=99))


def test_delete_stamps_updated_at_and_hides_the_harvest(service, store):
    harvest = service.create_harvest(new_harvest())

    service.delete_harvest(harvest.id)

    assert store.harvests[harvest.id].is_deleted is True
    assert store.harvests[harvest.id].updated_at == 200
    assert store.harvests[harvest.id].created_at == 100
    with pytest.raises(NotFoundError):
        service.get_harvest(harvest.id)


def test_list_filters_sorts_and_counts(service):
    service.create_harvest(new_harvest(weight_kg=10))
    service.create_harvest(new_harvest(weight_kg=30))
    service.create_harvest(new_harvest(weight_kg=20))
    service.create_harvest(new_harvest(farm_id=36, weight_kg=99))

    page = service.list_harvests(HarvestFilters(farm_id=35, sort="-weight_kg", limit=2))

    assert [h.weight_kg for h in page.items] == [30, 20]
    assert page.total == 3
    assert page.limit == 2


@pytest.mark.parametrize("action", ["get", "update", "delete"])
def test_missing_harvest_is_404(service, action):
    calls = {
        "get": lambda: service.get_harvest(999),
        "update": lambda: service.update_harvest(999, HarvestUpdate(weight_kg=1)),
        "delete": lambda: service.delete_harvest(999),
    }

    with pytest.raises(NotFoundError):
        calls[action]()


def test_update_is_404_if_the_harvest_vanishes_meanwhile(service, store, monkeypatch):
    harvest = service.create_harvest(new_harvest())
    monkeypatch.setattr(store, "update_harvest", lambda harvest_id, values: None)

    with pytest.raises(NotFoundError):
        service.update_harvest(harvest.id, HarvestUpdate(weight_kg=1))
