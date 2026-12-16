from types import SimpleNamespace
from typing import Any


class FakeHarvestStore:
    """In-memory stand-in for HarvestRepository, with soft delete."""

    def __init__(self):
        self.farms = {1, 2}
        self.crops = {1: "Basil", 2: "Mint"}
        self.grades = {1: "A", 2: "B"}
        self.harvests: dict[int, SimpleNamespace] = {}
        self._next_id = 1

    def list_harvests(
        self,
        *,
        limit,
        offset,
        farm_id,
        crop_id,
        quality_grade_id,
        harvested_from,
        harvested_to,
        sort_by,
        descending,
    ):
        rows = [h for h in self.harvests.values() if not h.is_deleted]
        if farm_id is not None:
            rows = [h for h in rows if h.farm_id == farm_id]
        if crop_id is not None:
            rows = [h for h in rows if h.crop_id == crop_id]
        if quality_grade_id is not None:
            rows = [h for h in rows if h.quality_grade_id == quality_grade_id]
        if harvested_from is not None:
            rows = [h for h in rows if h.harvested_at >= harvested_from]
        if harvested_to is not None:
            rows = [h for h in rows if h.harvested_at <= harvested_to]
        rows.sort(key=lambda h: (getattr(h, sort_by), h.id), reverse=descending)
        return rows[offset : offset + limit], len(rows)

    def get_harvest(self, harvest_id):
        harvest = self.harvests.get(harvest_id)
        return harvest if harvest and not harvest.is_deleted else None

    def farm_exists(self, farm_id):
        return farm_id in self.farms

    def crop_exists(self, crop_id):
        return crop_id in self.crops

    def quality_grade_exists(self, quality_grade_id):
        return quality_grade_id in self.grades

    def add_harvest(self, values: dict[str, Any]):
        harvest = SimpleNamespace(id=self._next_id, is_deleted=False, **values)
        self._next_id += 1
        self._set_refs(harvest)
        self.harvests[harvest.id] = harvest
        return harvest

    def update_harvest(self, harvest_id, values: dict[str, Any]):
        harvest = self.get_harvest(harvest_id)
        if harvest is None:
            return None
        for field, value in values.items():
            setattr(harvest, field, value)
        self._set_refs(harvest)
        return harvest

    def soft_delete_harvest(self, harvest_id, now):
        harvest = self.harvests[harvest_id]
        harvest.is_deleted = True
        harvest.updated_at = now

    def _set_refs(self, harvest):
        harvest.crop = SimpleNamespace(
            id=harvest.crop_id, name=self.crops[harvest.crop_id]
        )
        harvest.quality_grade = SimpleNamespace(
            id=harvest.quality_grade_id,
            name=self.grades[harvest.quality_grade_id],
        )
