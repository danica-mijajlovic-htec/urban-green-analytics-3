from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.crops import CropCreate, CropFilters, CropRead, CropUpdate
from api.schemas.pagination import Page
from api.services.clock import now_epoch


class CropStore(Protocol):
    def list_crops(
        self,
        *,
        limit: int,
        offset: int,
        category_id: int | None,
        name: str | None,
    ) -> tuple[list[Any], int]: ...

    def get_crop(self, crop_id: int) -> Any | None: ...

    def find_crop_by_name(self, name: str) -> Any | None: ...

    def category_exists(self, category_id: int) -> bool: ...

    def crop_has_harvests(self, crop_id: int) -> bool: ...

    def add_crop(self, values: dict[str, Any]) -> Any: ...

    def update_crop(self, crop_id: int, values: dict[str, Any]) -> Any | None: ...

    def soft_delete_crop(self, crop_id: int, now: int) -> None: ...


class CropService:
    def __init__(self, store: CropStore, clock: Callable[[], int] = now_epoch) -> None:
        self.store = store
        self.clock = clock

    def list_crops(self, filters: CropFilters) -> Page[CropRead]:
        crops, total = self.store.list_crops(
            limit=filters.limit,
            offset=filters.offset,
            category_id=filters.category_id,
            name=filters.name,
        )
        return Page[CropRead](
            items=[CropRead.model_validate(crop) for crop in crops],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_crop(self, crop_id: int) -> CropRead:
        crop = self.store.get_crop(crop_id)
        if crop is None:
            raise _not_found(crop_id)
        return CropRead.model_validate(crop)

    def create_crop(self, data: CropCreate) -> CropRead:
        self._ensure_category_exists(data.crop_category_id)
        self._ensure_name_is_free(data.name)
        now = self.clock()
        crop = self.store.add_crop(
            {**data.model_dump(), "created_at": now, "updated_at": now}
        )
        return CropRead.model_validate(crop)

    def update_crop(self, crop_id: int, data: CropUpdate) -> CropRead:
        if self.store.get_crop(crop_id) is None:
            raise _not_found(crop_id)
        values = data.model_dump(exclude_unset=True)
        if "crop_category_id" in values:
            self._ensure_category_exists(values["crop_category_id"])
        if "name" in values:
            self._ensure_name_is_free(values["name"], own_id=crop_id)
        values["updated_at"] = self.clock()
        crop = self.store.update_crop(crop_id, values)
        if crop is None:
            raise _not_found(crop_id)
        return CropRead.model_validate(crop)

    def delete_crop(self, crop_id: int) -> None:
        if self.store.get_crop(crop_id) is None:
            raise _not_found(crop_id)
        self.store.soft_delete_crop(crop_id, self.clock())

    def _ensure_category_exists(self, category_id: int) -> None:
        if not self.store.category_exists(category_id):
            raise UnprocessableError(
                f"Crop category {category_id} does not exist.",
                [{"field": "body.crop_category_id", "message": "Unknown id."}],
            )

    def _ensure_name_is_free(self, name: str, own_id: int | None = None) -> None:
        existing = self.store.find_crop_by_name(name)
        if existing is None or existing.id == own_id:
            return
        holder = "a deleted crop" if existing.is_deleted else "another crop"
        raise ConflictError(
            f"The name '{name}' is already used by {holder}.",
            [{"field": "body.name", "message": "Name already in use."}],
        )


def _not_found(crop_id: int) -> NotFoundError:
    return NotFoundError(f"Crop {crop_id} does not exist.")
