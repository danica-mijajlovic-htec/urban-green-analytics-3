import time
from typing import Protocol

from api.errors import ApplicationError, ErrorCode
from api.schemas.common import PaginatedResponse
from api.schemas.crops import (
    CropCreate,
    CropFilters,
    CropPatch,
    CropResponse,
)


class CropStore(Protocol):
    """Define the data access contract for crops."""

    def list_crops(self, filters: CropFilters) -> tuple[list[CropResponse], int]: ...

    def get_crop(
        self, crop_id: int, for_update: bool = False
    ) -> CropResponse | None: ...

    def crop_category_exists(self, crop_category_id: int) -> bool: ...

    def create_crop(self, data: CropCreate, now: int) -> CropResponse: ...

    def update_crop(self, crop_id: int, data: CropPatch, now: int) -> CropResponse: ...

    def crop_has_harvests(self, crop_id: int) -> bool: ...

    def delete_crop(self, crop_id: int, now: int) -> None: ...


def _require_crop(
    store: CropStore,
    crop_id: int,
    for_update: bool = False,
) -> CropResponse:
    crop = store.get_crop(crop_id, for_update=for_update)

    if crop is None:
        raise ApplicationError(
            ErrorCode.RESOURCE_NOT_FOUND,
            "Crop was not found.",
        )

    return crop


def _validate_category(
    store: CropStore,
    category_id: int | None,
) -> None:
    if category_id is not None and not store.crop_category_exists(category_id):
        raise ApplicationError(
            ErrorCode.INVALID_REFERENCE,
            "crop_category_id does not reference an active category.",
        )


def list_crops(
    store: CropStore,
    filters: CropFilters,
) -> PaginatedResponse[CropResponse]:
    items, total = store.list_crops(filters)

    return PaginatedResponse[CropResponse](
        items=items,
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_crop(store: CropStore, crop_id: int) -> CropResponse:
    return _require_crop(store, crop_id)


def create_crop(
    store: CropStore,
    data: CropCreate,
) -> CropResponse:
    _validate_category(store, data.crop_category_id)

    return store.create_crop(data, int(time.time()))


def update_crop(
    store: CropStore,
    crop_id: int,
    data: CropPatch,
) -> CropResponse:
    _require_crop(store, crop_id, for_update=True)
    _validate_category(store, data.crop_category_id)

    return store.update_crop(crop_id, data, int(time.time()))


def delete_crop(store: CropStore, crop_id: int) -> None:
    _require_crop(store, crop_id, for_update=True)

    if store.crop_has_harvests(crop_id):
        raise ApplicationError(
            ErrorCode.RESOURCE_IN_USE,
            "Crop is referenced by active harvests.",
        )

    store.delete_crop(crop_id, int(time.time()))
