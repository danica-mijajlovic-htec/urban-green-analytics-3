from types import SimpleNamespace
from typing import Any


class FakeHarvestStore:
    def __init__(self) -> None:
        self.harvests: dict[int, Any] = {}
        self.next_id = 1
        self.last_list_params: dict[str, Any] = {}

        self.references = {
            "farm": {
                1: SimpleNamespace(id=1, name="Urban Farm"),
                2: SimpleNamespace(id=2, name="Green Farm"),
            },
            "crop": {
                1: SimpleNamespace(id=1, name="Tomato"),
                2: SimpleNamespace(id=2, name="Basil"),
            },
            "quality_grade": {
                1: SimpleNamespace(
                    id=1,
                    name="Premium",
                    description="Highest quality.",
                ),
                2: SimpleNamespace(
                    id=2,
                    name="Standard",
                    description="Standard quality.",
                ),
            },
        }

    def list_harvests(self, **params: Any) -> tuple[list[Any], int]:
        self.last_list_params = params

        rows = [harvest for harvest in self.harvests.values() if not harvest.is_deleted]

        offset = params["offset"]
        limit = params["limit"]

        return rows[offset : offset + limit], len(rows)

    def get_harvest(self, harvest_id: int) -> Any | None:
        harvest = self.harvests.get(harvest_id)

        if harvest is None or harvest.is_deleted:
            return None

        return harvest

    def reference_exists(self, kind: str, ref_id: int) -> bool:
        return ref_id in self.references[kind]

    def add_harvest(self, values: dict[str, Any]) -> Any:
        harvest = SimpleNamespace(
            id=self.next_id,
            is_deleted=False,
            **values,
        )

        self._attach_references(harvest)
        self.harvests[harvest.id] = harvest
        self.next_id += 1

        return harvest

    def update_harvest(self, harvest_id: int, values: dict[str, Any]) -> Any | None:
        harvest = self.get_harvest(harvest_id)

        if harvest is None:
            return None

        for field, value in values.items():
            setattr(harvest, field, value)

        self._attach_references(harvest)

        return harvest

    def soft_delete_harvest(self, harvest_id: int, now: int) -> None:
        harvest = self.get_harvest(harvest_id)

        if harvest is not None:
            harvest.is_deleted = True
            harvest.updated_at = now

    def _attach_references(self, harvest: Any) -> None:
        harvest.farm = self.references["farm"][harvest.farm_id]
        harvest.crop = self.references["crop"][harvest.crop_id]
        harvest.quality_grade = self.references["quality_grade"][
            harvest.quality_grade_id
        ]
