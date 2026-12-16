from decimal import Decimal
from types import SimpleNamespace
from typing import Any


class FakeHarvestStore:
    # In-memory stand-in for the harvest repository.

    def __init__(self):
        self.references = {"farm": {1, 2}, "crop": {1, 2}, "quality_grade": {1, 2}}
        self.harvests: dict[int, SimpleNamespace] = {}
        self.list_calls: list[dict[str, Any]] = []
        self._next_id = 1

    def seed(self, **values) -> SimpleNamespace:
        # Add a harvest with every column under the test's control.
        defaults = {
            "farm_id": 1,
            "crop_id": 1,
            "quality_grade_id": 1,
            "weight_kg": Decimal("10.50"),
            "harvested_at": 100,
            "created_at": 200,
            "updated_at": 200,
        }
        return self._store({**defaults, **values})

    def list_harvests(self, *, limit, offset, **filters):
        self.list_calls.append({"limit": limit, "offset": offset, **filters})
        rows = [h for h in self.harvests.values() if not h.is_deleted]
        return rows[offset : offset + limit], len(rows)

    def get_harvest(self, harvest_id):
        harvest = self.harvests.get(harvest_id)
        return harvest if harvest and not harvest.is_deleted else None

    def reference_exists(self, kind, ref_id):
        return ref_id in self.references[kind]

    def add_harvest(self, values: dict[str, Any]):
        return self._store(values)

    def update_harvest(self, harvest_id, values: dict[str, Any]):
        harvest = self.get_harvest(harvest_id)
        if harvest is None:
            return None
        for field, value in values.items():
            setattr(harvest, field, value)
        return harvest

    def soft_delete_harvest(self, harvest_id, now):
        harvest = self.harvests[harvest_id]
        harvest.is_deleted = True
        harvest.updated_at = now

    def _store(self, values: dict[str, Any]):
        harvest = SimpleNamespace(id=self._next_id, **{"is_deleted": False, **values})
        self.harvests[harvest.id] = harvest
        self._next_id += 1
        return harvest
