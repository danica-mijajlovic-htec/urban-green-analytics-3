from decimal import Decimal
from types import SimpleNamespace
from typing import Any


def _ref(ref_id: int, name: str, deleted: bool = False) -> SimpleNamespace:
    return SimpleNamespace(id=ref_id, name=name, is_deleted=deleted)


class FakeHarvestStore:
    """In-memory stand-in for the harvest repository."""

    def __init__(self):
        self.farms = {
            1: _ref(1, "UG Farm 001"),
            2: _ref(2, "UG Farm 002"),
            3: _ref(3, "Closed Farm", deleted=True),
        }
        self.crops = {1: _ref(1, "Basil"), 2: _ref(2, "Kale")}
        self.quality_grades = {
            1: _ref(1, "Grade A - Premium"),
            2: _ref(2, "Grade B - Standard"),
        }
        self.harvests: dict[int, SimpleNamespace] = {}
        self._next_id = 1

    def put(
        self,
        *,
        farm_id: int = 1,
        crop_id: int = 1,
        quality_grade_id: int = 1,
        weight_kg: Decimal = Decimal("10.00"),
        harvested_at: int = 1000,
        created_at: int = 2000,
        is_deleted: bool = False,
    ) -> SimpleNamespace:
        """Add a harvest as if it were already in the database."""
        harvest = SimpleNamespace(
            id=self._next_id,
            farm_id=farm_id,
            crop_id=crop_id,
            quality_grade_id=quality_grade_id,
            weight_kg=weight_kg,
            harvested_at=harvested_at,
            created_at=created_at,
            updated_at=created_at,
            is_deleted=is_deleted,
        )
        self._next_id += 1
        self._attach(harvest)
        self.harvests[harvest.id] = harvest
        return harvest

    def list_harvests(
        self,
        *,
        farm_scope=None,
        limit,
        offset,
        farm_id,
        crop_id,
        quality_grade_id,
        harvested_from,
        harvested_to,
        sort,
    ):
        rows = [
            h
            for h in self.harvests.values()
            if not h.is_deleted and (farm_scope is None or h.farm_id in farm_scope)
        ]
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
        field = sort.lstrip("-")
        rows.sort(key=lambda h: (getattr(h, field), h.id), reverse=sort.startswith("-"))
        return rows[offset : offset + limit], len(rows)

    def get_harvest(self, harvest_id, *, farm_scope=None):
        harvest = self.harvests.get(harvest_id)
        return (
            harvest
            if (
                harvest
                and not harvest.is_deleted
                and (farm_scope is None or harvest.farm_id in farm_scope)
            )
            else None
        )

    def reference_exists(self, kind, ref_id):
        table = {
            "farm": self.farms,
            "crop": self.crops,
            "quality_grade": self.quality_grades,
        }[kind]
        row = table.get(ref_id)
        # Like the database: deleted references are hidden.
        return row is not None and not row.is_deleted

    def add_harvest(self, values: dict[str, Any], *, farm_scope=None):
        if farm_scope is not None and values["farm_id"] not in farm_scope:
            return None
        harvest = SimpleNamespace(id=self._next_id, is_deleted=False, **values)
        self._next_id += 1
        self._attach(harvest)
        self.harvests[harvest.id] = harvest
        return harvest

    def update_harvest(self, harvest_id, values: dict[str, Any], *, farm_scope=None):
        harvest = self.get_harvest(harvest_id, farm_scope=farm_scope)
        if (
            "farm_id" in values
            and farm_scope is not None
            and values["farm_id"] not in farm_scope
        ):
            return None
        if harvest is None:
            return None
        for field, value in values.items():
            setattr(harvest, field, value)
        self._attach(harvest)
        return harvest

    def soft_delete_harvest(self, harvest_id, now, *, farm_scope=None):
        harvest = self.get_harvest(harvest_id, farm_scope=farm_scope)

        if harvest is None:
            return False

        harvest.is_deleted = True
        harvest.updated_at = now
        return True

    def _attach(self, harvest):
        harvest.farm = self.farms[harvest.farm_id]
        harvest.crop = self.crops[harvest.crop_id]
        harvest.quality_grade = self.quality_grades[harvest.quality_grade_id]
