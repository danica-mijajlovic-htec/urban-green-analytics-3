import itertools
from decimal import Decimal

import pytest

from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import HarvestCreate, HarvestUpdate
from api.services.harvests import HarvestService
from api.tests.fake_harvest_store import FakeHarvestStore

NEW_HARVEST = HarvestCreate(
    farm_id=1,
    crop_id=1,
    quality_grade_id=1,
    weight_kg=Decimal("10.5"),
    harvested_at=50,
)


@pytest.fixture
def store() -> FakeHarvestStore:
    return FakeHarvestStore()


@pytest.fixture
def clock():
    ticks = itertools.count(100, 100)  # 100, 200, 300, ...
    return lambda: next(ticks)


@pytest.fixture
def harvests(store, clock) -> HarvestService:
    return HarvestService(store, clock)


def test_create_sets_the_creation_time_and_keeps_the_harvest_time(harvests):
    harvest = harvests.create_harvest(NEW_HARVEST)

    assert harvest.harvested_at == 50
    assert harvest.created_at == harvest.updated_at == 100


def test_create_rejects_a_harvest_time_in_the_future(harvests, store):
    data = NEW_HARVEST.model_copy(update={"harvested_at": 101})

    with pytest.raises(UnprocessableError) as error:
        harvests.create_harvest(data)

    assert error.value.details[0]["field"] == "body.harvested_at"
    assert store.harvests == {}


def test_create_accepts_a_harvest_time_of_right_now(harvests):
    data = NEW_HARVEST.model_copy(update={"harvested_at": 100})

    assert harvests.create_harvest(data).harvested_at == 100


def test_update_changes_updated_at_but_never_the_other_two_times(harvests):
    harvest = harvests.create_harvest(NEW_HARVEST)

    updated = harvests.update_harvest(
        harvest.id, HarvestUpdate(weight_kg=Decimal("20"))
    )

    assert updated.weight_kg == 20
    assert updated.harvested_at == 50
    assert updated.created_at == 100
    assert updated.updated_at == 200


def test_update_cannot_move_the_harvest_after_its_creation_time(harvests):
    harvest = harvests.create_harvest(NEW_HARVEST)  # created_at is 100

    with pytest.raises(UnprocessableError):
        harvests.update_harvest(harvest.id, HarvestUpdate(harvested_at=101))

    updated = harvests.update_harvest(harvest.id, HarvestUpdate(harvested_at=100))
    assert updated.harvested_at == 100


def test_delete_marks_the_harvest_and_refreshes_updated_at(harvests, store):
    harvest = harvests.create_harvest(NEW_HARVEST)  # 100

    harvests.delete_harvest(harvest.id)  # 200

    assert store.harvests[harvest.id].is_deleted is True
    assert store.harvests[harvest.id].created_at == 100
    assert store.harvests[harvest.id].updated_at == 200


def test_update_and_delete_of_a_missing_harvest_are_404(harvests):
    with pytest.raises(NotFoundError):
        harvests.update_harvest(42, HarvestUpdate(weight_kg=Decimal("1")))
    with pytest.raises(NotFoundError):
        harvests.delete_harvest(42)


def test_update_is_404_if_the_harvest_vanishes_meanwhile(harvests, store, monkeypatch):
    harvest = harvests.create_harvest(NEW_HARVEST)
    monkeypatch.setattr(store, "update_harvest", lambda harvest_id, values: None)

    with pytest.raises(NotFoundError):
        harvests.update_harvest(harvest.id, HarvestUpdate(weight_kg=Decimal("1")))
