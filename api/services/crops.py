import time
from typing import Protocol

from api.data_access.models.crop import Crop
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

    def list_crops(
        self,
        *,
        limit: int,
        offset: int,
        name: str | None = None,
        crop_category_id: int | None = None,
    ) -> tuple[list[Crop], int]: ...

    def get_crop(self, crop_id: int, for_update: bool = False) -> Crop | None: ...

    def crop_category_exists(self, crop_category_id: int) -> bool: ...

    def create_crop(self, data: dict[str, object], now: int) -> Crop: ...

    def update_crop(
        self, crop_id: int, changes: dict[str, object], now: int
    ) -> Crop: ...

    def crop_has_harvests(self, crop_id: int) -> bool: ...

    def delete_crop(self, crop_id: int, now: int) -> None: ...

    def commit(self) -> None: ...


def _require_crop(
    store: CropStore,
    crop_id: int,
    for_update: bool = False,
) -> Crop:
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
    rows, total = store.list_crops(
        limit=filters.limit,
        offset=filters.offset,
        name=filters.name,
        crop_category_id=filters.crop_category_id,
    )
    items = [CropResponse.model_validate(row) for row in rows]

    return PaginatedResponse[CropResponse](
        items=items,
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_crop(store: CropStore, crop_id: int) -> CropResponse:
    return CropResponse.model_validate(_require_crop(store, crop_id))


def create_crop(
    store: CropStore,
    data: CropCreate,
) -> CropResponse:
    _validate_category(store, data.crop_category_id)

    crop = store.create_crop(data.model_dump(), int(time.time()))
    response = CropResponse.model_validate(crop)
    store.commit()
    return response


def update_crop(
    store: CropStore,
    crop_id: int,
    data: CropPatch,
) -> CropResponse:
    _require_crop(store, crop_id, for_update=True)
    _validate_category(store, data.crop_category_id)

    crop = store.update_crop(
        crop_id,
        data.model_dump(exclude_unset=True),
        int(time.time()),
    )
    response = CropResponse.model_validate(crop)
    store.commit()
    return response


def delete_crop(store: CropStore, crop_id: int) -> None:
    _require_crop(store, crop_id, for_update=True)

    if store.crop_has_harvests(crop_id):
        raise ApplicationError(
            ErrorCode.RESOURCE_IN_USE,
            "Crop is referenced by active harvests.",
        )

    store.delete_crop(crop_id, int(time.time()))
    store.commit()
