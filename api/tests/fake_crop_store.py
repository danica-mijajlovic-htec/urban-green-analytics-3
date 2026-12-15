from types import SimpleNamespace
from typing import Any


class FakeCropStore:
    """In-memory stand-in for CropRepository, soft delete included."""

    def __init__(self):
        self.categories = {1: "Herbs", 2: "Leafy Greens"}
        self.crops: dict[int, SimpleNamespace] = {}
        # self.harvested_crop_ids: set[int] = set()
        self._next_id = 1

    def _active(self):
        return [crop for crop in self.crops.values() if not crop.is_deleted]

    def list_crops(self, *, limit, offset, category_id, name):
        rows = self._active()
        if category_id is not None:
            rows = [c for c in rows if c.crop_category_id == category_id]
        if name is not None:
            rows = [c for c in rows if name.lower() in c.name.lower()]
        return rows[offset : offset + limit], len(rows)

    def get_crop(self, crop_id):
        crop = self.crops.get(crop_id)
        return crop if crop and not crop.is_deleted else None

    def find_crop_by_name(self, name):
        return next((c for c in self.crops.values() if c.name == name), None)

    def category_exists(self, category_id):
        return category_id in self.categories

    # def crop_has_harvests(self, crop_id):
    # return crop_id in self.harvested_crop_ids

    def add_crop(self, values: dict[str, Any]):
        crop = SimpleNamespace(id=self._next_id, is_deleted=False, **values)
        self._next_id += 1
        self._set_category(crop)
        self.crops[crop.id] = crop
        return crop

    def update_crop(self, crop_id, values: dict[str, Any]):
        crop = self.get_crop(crop_id)
        if crop is None:
            return None
        for field, value in values.items():
            setattr(crop, field, value)
        self._set_category(crop)
        return crop

    def soft_delete_crop(self, crop_id, now):
        crop = self.crops[crop_id]
        crop.is_deleted = True
        crop.updated_at = now

    def _set_category(self, crop):
        crop.crop_category = SimpleNamespace(
            id=crop.crop_category_id,
            name=self.categories[crop.crop_category_id],
        )
