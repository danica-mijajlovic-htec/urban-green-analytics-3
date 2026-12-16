import itertools

import pytest

from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import HarvestCreate, HarvestUpdate
from api.services.harvests import HarvestService
from api.tests.fake_harvest_store import FakeHarvestStore

NEW = HarvestCreate(
    farm_id=1, crop_id=1, quality_grade_id=1, weight_kg=10.5, harvested_at=50
)


@pytest.fixture
def store() -> FakeHarvestStore:
    return FakeHarvestStore()


@pytest.fixture
def service(store) -> HarvestService:
    ticks = itertools.count(100, 100)  # 100, 200, 300, ...
    return HarvestService(store, clock=lambda: next(ticks))


def test_create_keeps_harvest_time_and_stamps_created_at(service):
    harvest = service.create_harvest(NEW)

    assert harvest.harvested_at == 50
    assert harvest.created_at == harvest.updated_at == 100


def test_create_accepts_a_harvest_logged_late(service):
    harvest = service.create_harvest(NEW.model_copy(update={"harvested_at": 1}))

    assert harvest.harvested_at == 1
    assert harvest.created_at == 100


def test_create_rejects_a_future_harvest_time(service):
    with pytest.raises(UnprocessableError) as error:
        service.create_harvest(NEW.model_copy(update={"harvested_at": 101}))

    assert error.value.details[0]["field"] == "body.harvested_at"


def test_create_accepts_a_harvest_at_exactly_now(service):
    assert (
        service.create_harvest(
            NEW.model_copy(update={"harvested_at": 100})
        ).harvested_at
        == 100
    )


def test_create_reports_every_unknown_reference(service):
    data = NEW.model_copy(update={"farm_id": 9, "crop_id": 9, "quality_grade_id": 9})

    with pytest.raises(UnprocessableError) as error:
        service.create_harvest(data)

    assert {d["field"] for d in error.value.details} == {
        "body.farm_id",
        "body.crop_id",
        "body.quality_grade_id",
    }


def test_update_changes_updated_at_but_not_created_at(service):
    harvest = service.create_harvest(NEW)

    updated = service.update_harvest(harvest.id, HarvestUpdate(weight_kg=11))

    assert updated.weight_kg == 11
    assert updated.created_at == 100
    assert updated.updated_at == 200


def test_update_can_move_harvest_time_earlier(service):
    harvest = service.create_harvest(NEW)

    updated = service.update_harvest(harvest.id, HarvestUpdate(harvested_at=10))

    assert updated.harvested_at == 10


def test_update_rejects_a_time_after_created_at_even_if_not_future(service):
    harvest = service.create_harvest(NEW)  # created_at 100; the clock is now 200

    with pytest.raises(UnprocessableError) as error:
        service.update_harvest(harvest.id, HarvestUpdate(harvested_at=150))

    assert error.value.details[0]["field"] == "body.harvested_at"


def test_update_rejects_an_unknown_grade(service):
    harvest = service.create_harvest(NEW)

    with pytest.raises(UnprocessableError):
        service.update_harvest(harvest.id, HarvestUpdate(quality_grade_id=99))


def test_update_missing_harvest_is_404(service):
    with pytest.raises(NotFoundError):
        service.update_harvest(42, HarvestUpdate(weight_kg=1))


def test_update_is_404_if_the_harvest_vanishes_meanwhile(service, store, monkeypatch):
    harvest = service.create_harvest(NEW)
    monkeypatch.setattr(store, "update_harvest", lambda harvest_id, values: None)

    with pytest.raises(NotFoundError):
        service.update_harvest(harvest.id, HarvestUpdate(weight_kg=1))


def test_delete_stamps_updated_at_and_hides_the_harvest(service, store):
    harvest = service.create_harvest(NEW)

    service.delete_harvest(harvest.id)

    assert store.harvests[harvest.id].is_deleted is True
    assert store.harvests[harvest.id].updated_at == 200
    assert store.harvests[harvest.id].created_at == 100
    with pytest.raises(NotFoundError):
        service.get_harvest(harvest.id)


def test_delete_missing_harvest_is_404(service):
    with pytest.raises(NotFoundError):
        service.delete_harvest(42)
