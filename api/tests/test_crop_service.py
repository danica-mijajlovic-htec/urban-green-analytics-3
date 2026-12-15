import itertools

import pytest

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.crops import CropCreate, CropUpdate
from api.services.crops import CropService
from api.tests.fake_crop_store import FakeCropStore

NEW_CROP = CropCreate(name="Basil", crop_category_id=1, description="Sweet basil.")


@pytest.fixture
def store() -> FakeCropStore:
    return FakeCropStore()


@pytest.fixture
def service(store: FakeCropStore) -> CropService:
    ticks = itertools.count(100, 100)  # 100, 200, 300, ...
    return CropService(store, clock=lambda: next(ticks))


def test_create_sets_both_timestamps(service):
    crop = service.create_crop(NEW_CROP)

    assert crop.created_at == crop.updated_at == 100


def test_update_changes_updated_at_but_not_created_at(service):
    crop = service.create_crop(NEW_CROP)

    updated = service.update_crop(crop.id, CropUpdate(description="Fresh."))

    assert updated.description == "Fresh."
    assert updated.created_at == 100
    assert updated.updated_at == 200


def test_update_keeps_fields_that_were_not_sent(service):
    crop = service.create_crop(NEW_CROP)

    updated = service.update_crop(crop.id, CropUpdate(crop_category_id=2))

    assert updated.name == "Basil"
    assert updated.crop_category.name == "Leafy Greens"


def test_update_may_resend_the_crops_own_name(service):
    crop = service.create_crop(NEW_CROP)

    updated = service.update_crop(crop.id, CropUpdate(name="Basil"))

    assert updated.name == "Basil"


def test_delete_stamps_updated_at_and_hides_the_crop(service, store):
    crop = service.create_crop(NEW_CROP)

    service.delete_crop(crop.id)

    assert store.crops[crop.id].is_deleted is True
    assert store.crops[crop.id].updated_at == 200
    assert store.crops[crop.id].created_at == 100
    with pytest.raises(NotFoundError):
        service.get_crop(crop.id)


def test_name_of_a_deleted_crop_stays_reserved(service):
    crop = service.create_crop(NEW_CROP)
    service.delete_crop(crop.id)

    with pytest.raises(ConflictError) as error:
        service.create_crop(NEW_CROP)

    assert "deleted" in str(error.value)


def test_unknown_category_is_rejected(service):
    with pytest.raises(UnprocessableError):
        service.create_crop(CropCreate(name="X", crop_category_id=99, description="x"))


def test_update_is_404_if_the_crop_vanishes_meanwhile(service, store, monkeypatch):
    crop = service.create_crop(NEW_CROP)
    monkeypatch.setattr(store, "update_crop", lambda crop_id, values: None)

    with pytest.raises(NotFoundError):
        service.update_crop(crop.id, CropUpdate(description="x"))
