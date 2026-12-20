from decimal import Decimal

import pytest

from api.authorization import Access
from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import HarvestCreate, HarvestUpdate
from api.services.harvests import HarvestService
from api.tests.fake_harvest_store import FakeHarvestStore

EVERYTHING = Access(None)
NOW = 1_800_000_000


def make_service(store: FakeHarvestStore | None = None) -> HarvestService:
    return HarvestService(store or FakeHarvestStore(), clock=lambda: NOW)


def new_harvest(**changes) -> HarvestCreate:
    data = {
        "farm_id": 1,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": Decimal("12.50"),
        "harvested_at": NOW - 3600,
    }
    return HarvestCreate(**{**data, **changes})


def test_create_sets_both_times_to_now():
    harvest = make_service().create_harvest(EVERYTHING, new_harvest())

    assert harvest.created_at == NOW
    assert harvest.updated_at == NOW
    assert harvest.harvested_at == NOW - 3600


def test_create_accepts_a_harvest_logged_right_away():
    harvest = make_service().create_harvest(EVERYTHING, new_harvest(harvested_at=NOW))

    assert harvest.harvested_at == NOW


def test_create_rejects_a_harvest_one_second_in_the_future():
    with pytest.raises(UnprocessableError) as error:
        make_service().create_harvest(EVERYTHING, new_harvest(harvested_at=NOW + 1))

    assert error.value.details[0]["field"] == "body.harvested_at"


def test_update_sets_updated_at_and_keeps_created_at():
    store = FakeHarvestStore()
    existing = store.put(created_at=5000)

    harvest = make_service(store).update_harvest(
        EVERYTHING, existing.id, HarvestUpdate(weight_kg=Decimal("20.00"))
    )

    assert harvest.updated_at == NOW
    assert harvest.created_at == 5000


def test_update_accepts_a_harvest_time_equal_to_created_at():
    store = FakeHarvestStore()
    existing = store.put(created_at=5000)

    harvest = make_service(store).update_harvest(
        EVERYTHING, existing.id, HarvestUpdate(harvested_at=5000)
    )

    assert harvest.harvested_at == 5000


def test_update_rejects_a_harvest_time_after_created_at_even_if_not_future():
    store = FakeHarvestStore()
    existing = store.put(created_at=5000)

    with pytest.raises(UnprocessableError):
        make_service(store).update_harvest(
            EVERYTHING, existing.id, HarvestUpdate(harvested_at=5001)
        )


def test_delete_sets_updated_at_to_now():
    store = FakeHarvestStore()
    existing = store.put()

    make_service(store).delete_harvest(EVERYTHING, existing.id)

    assert store.harvests[existing.id].is_deleted is True
    assert store.harvests[existing.id].updated_at == NOW


def test_update_and_delete_of_a_missing_harvest_raise_not_found():
    service = make_service()

    with pytest.raises(NotFoundError):
        service.update_harvest(EVERYTHING, 999, HarvestUpdate(weight_kg=Decimal("1")))
    with pytest.raises(NotFoundError):
        service.delete_harvest(EVERYTHING, 999)


class HarvestDeletedMeanwhileStore(FakeHarvestStore):
    """The harvest is there when checked, but gone when updated."""

    def update_harvest(self, access, harvest_id, values):
        return None


def test_update_of_a_harvest_deleted_meanwhile_raises_not_found():
    store = HarvestDeletedMeanwhileStore()
    existing = store.put()

    with pytest.raises(NotFoundError):
        make_service(store).update_harvest(
            EVERYTHING, existing.id, HarvestUpdate(weight_kg=Decimal("20.00"))
        )
