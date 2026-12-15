from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.models import CommonColumns, Crop, CropCategory
from api.pagination import PageParams
from api.schemas.common import ErrorDetail, Page
from api.schemas.crops import CropCreate, CropFilters, CropOut, CropUpdate


class CropStore(Protocol):
    def list(
        self, filters: CropFilters, page: PageParams
    ) -> tuple[list[Crop], int]: ...
    def get(self, crop_id: int) -> Crop | None: ...
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...
    def reference_exists(self, model: type[CommonColumns], ref_id: int) -> bool: ...
    def add(self, crop: Crop) -> None: ...
    def mark_deleted(self, crop: Crop) -> None: ...
    def commit(self) -> None: ...


_REFERENCES = (("crop_category_id", "crop_category_id", CropCategory, "Crop category"),)


def _get_or_404(store: CropStore, crop_id: int) -> Crop:
    crop = store.get(crop_id)
    if crop is None:
        raise NotFoundError(f"Crop {crop_id} not found.")
    return crop


def _check_name(store: CropStore, name: str, exclude_id: int | None = None) -> None:
    if store.name_taken(name, exclude_id=exclude_id):
        raise ConflictError(
            f"A crop named '{name}' already exists.",
            details=[ErrorDetail(field="name", message="Already taken.")],
        )


def _check_references(store: CropStore, values: dict[str, Any]) -> None:
    for key, field, model, label in _REFERENCES:
        ref_id = values.get(key)
        if ref_id is not None and not store.reference_exists(model, ref_id):
            raise InvalidReferenceError(
                f"{label} {ref_id} does not exist.",
                details=[ErrorDetail(field=field, message="Does not exist.")],
            )


def list_crops(
    store: CropStore, filters: CropFilters, page: PageParams
) -> Page[CropOut]:
    crops, total = store.list(filters, page)
    return Page[CropOut](
        items=[CropOut.from_model(crop) for crop in crops],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


def get_crop(store: CropStore, crop_id: int) -> CropOut:
    return CropOut.from_model(_get_or_404(store, crop_id))


def create_crop(store: CropStore, data: CropCreate) -> CropOut:
    _check_name(store, data.name)
    _check_references(store, {"crop_category_id": data.crop_category_id})
    crop = Crop(
        name=data.name,
        crop_category_id=data.crop_category_id,
        description=data.description,
    )
    store.add(crop)
    store.commit()
    return get_crop(store, crop.id)


def update_crop(store: CropStore, crop_id: int, data: CropUpdate) -> CropOut:
    crop = _get_or_404(store, crop_id)
    changes = data.model_dump(exclude_unset=True)

    if "name" in changes:
        _check_name(store, changes["name"], exclude_id=crop.id)
    _check_references(store, changes)

    for field, value in changes.items():
        setattr(crop, field, value)
    store.commit()
    return get_crop(store, crop.id)


def delete_crop(store: CropStore, crop_id: int) -> None:
    """Soft-delete the crop. Harvests that refer to it are kept."""
    crop = _get_or_404(store, crop_id)
    store.mark_deleted(crop)
    store.commit()
