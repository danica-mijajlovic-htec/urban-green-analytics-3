from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import NotFoundError, UnknownReferenceError
from api.schemas.crop import CropCreate, CropResponse, CropUpdate
from api.schemas.pagination import Page, PageParams


class CropData(Protocol):
    def list_crops(
        self, limit: int, offset: int, category_id: int | None
    ) -> tuple[Sequence[Any], int]: ...
    def get_crop(self, crop_id: int) -> Any | None: ...
    def find_category_id(self, name: str) -> int | None: ...
    def add_crop(self, name: str, category_id: int, description: str) -> Any: ...
    def update_crop(self, crop: Any, changes: dict[str, Any]) -> Any: ...
    def delete_crop(self, crop: Any) -> None: ...


def to_response(crop: Any) -> CropResponse:
    return CropResponse(
        id=crop.id,
        name=crop.name,
        category=crop.category.name,
        description=crop.description,
        created_at=crop.created_at,
        updated_at=crop.updated_at,
    )


def _category_id(data: CropData, name: str) -> int:
    category_id = data.find_category_id(name)
    if category_id is None:
        raise UnknownReferenceError(f"Crop category '{name}' does not exist.")
    return category_id


def _existing_crop(data: CropData, crop_id: int) -> Any:
    crop = data.get_crop(crop_id)
    if crop is None:
        raise NotFoundError(f"Crop {crop_id} does not exist.")
    return crop


def list_crops(
    data: CropData, params: PageParams, category: str | None
) -> Page[CropResponse]:
    category_id = None if category is None else _category_id(data, category)
    rows, total = data.list_crops(params.limit, params.offset, category_id)
    return Page(
        items=[to_response(crop) for crop in rows],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def get_crop(data: CropData, crop_id: int) -> CropResponse:
    return to_response(_existing_crop(data, crop_id))


def create_crop(data: CropData, body: CropCreate) -> CropResponse:
    category_id = _category_id(data, body.category)
    crop = data.add_crop(body.name, category_id, body.description)
    return to_response(crop)


def update_crop(data: CropData, crop_id: int, body: CropUpdate) -> CropResponse:
    crop = _existing_crop(data, crop_id)
    changes = body.model_dump(exclude_unset=True)
    if "category" in changes:
        changes["crop_category_id"] = _category_id(data, changes.pop("category"))
    return to_response(data.update_crop(crop, changes))


def delete_crop(data: CropData, crop_id: int) -> None:
    data.delete_crop(_existing_crop(data, crop_id))
