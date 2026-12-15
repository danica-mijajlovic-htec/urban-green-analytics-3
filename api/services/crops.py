from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.schemas.crops import CropCreate, CropListParams, CropUpdate
from api.services import clock
from api.services.pagination import build_page


class CropStore(Protocol):
    def list_crops(
        self, limit: int, offset: int, crop_category_id: int | None
    ) -> tuple[Sequence[Any], int]: ...
    def get_crop(self, crop_id: int) -> Any | None: ...
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...
    def category_exists(self, category_id: int) -> bool: ...
    def create_crop(self, values: dict[str, Any]) -> int: ...
    def update_crop(self, crop_id: int, changes: dict[str, Any]) -> None: ...


def _check_name_is_free(store: CropStore, name: str, exclude_id: int | None = None):
    if store.name_taken(name, exclude_id):
        raise ConflictError(
            f"A crop named '{name}' already exists. "
            "Names stay reserved after a crop is deleted."
        )


def _check_category_exists(store: CropStore, category_id: int):
    if not store.category_exists(category_id):
        raise InvalidReferenceError(f"Crop category {category_id} does not exist")


def list_crops(store: CropStore, params: CropListParams):
    items, total = store.list_crops(
        params.limit, params.offset, params.crop_category_id
    )
    return build_page(items, total, params)


def get_crop(store: CropStore, crop_id: int):
    crop = store.get_crop(crop_id)
    if crop is None:
        raise NotFoundError(f"Crop {crop_id} not found")
    return crop


def create_crop(store: CropStore, data: CropCreate):
    _check_name_is_free(store, data.name)
    _check_category_exists(store, data.crop_category_id)
    now = clock.now()
    crop_id = store.create_crop(
        {**data.model_dump(), "created_at": now, "updated_at": now}
    )
    return get_crop(store, crop_id)


def update_crop(store: CropStore, crop_id: int, data: CropUpdate):
    get_crop(store, crop_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        _check_name_is_free(store, changes["name"], exclude_id=crop_id)
    if "crop_category_id" in changes:
        _check_category_exists(store, changes["crop_category_id"])
    store.update_crop(crop_id, {**changes, "updated_at": clock.now()})
    return get_crop(store, crop_id)


def delete_crop(store: CropStore, crop_id: int):
    get_crop(store, crop_id)
    store.update_crop(crop_id, {"is_deleted": True, "updated_at": clock.now()})
