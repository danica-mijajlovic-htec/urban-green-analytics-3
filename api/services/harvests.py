from collections.abc import Callable
from typing import Any, Protocol

from api.authorization_types import FarmScope
from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestRead,
    HarvestReference,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.services.clock import now_epoch

REFERENCE_FIELDS = {
    "farm_id": ("farm", "Farm"),
    "crop_id": ("crop", "Crop"),
    "quality_grade_id": ("quality_grade", "Quality grade"),
}


class HarvestStore(Protocol):
    def list_harvests(
        self,
        *,
        farm_scope: FarmScope,
        limit: int,
        offset: int,
        farm_id: int | None,
        crop_id: int | None,
        quality_grade_id: int | None,
        harvested_from: int | None,
        harvested_to: int | None,
        sort: str,
    ) -> tuple[list[Any], int]: ...
    def get_harvest(self, harvest_id: int, *, farm_scope: FarmScope) -> Any | None: ...
    def reference_exists(self, kind: str, ref_id: int) -> bool: ...
    def add_harvest(
        self, values: dict[str, Any], *, farm_scope: FarmScope
    ) -> Any | None: ...
    def update_harvest(
        self, harvest_id: int, values: dict[str, Any], *, farm_scope: FarmScope
    ) -> Any | None: ...
    def soft_delete_harvest(
        self, harvest_id: int, now: int, *, farm_scope: FarmScope
    ) -> bool: ...


def harvest_to_read(harvest: Any) -> HarvestRead:
    """The client's view of a harvest, not the table's layout."""
    return HarvestRead(
        id=harvest.id,
        farm=HarvestReference.model_validate(harvest.farm),
        crop=HarvestReference.model_validate(harvest.crop),
        quality_grade=HarvestReference.model_validate(harvest.quality_grade),
        weight_kg=harvest.weight_kg,
        harvested_at=harvest.harvested_at,
        created_at=harvest.created_at,
        updated_at=harvest.updated_at,
    )


class HarvestService:
    def __init__(
        self,
        store: HarvestStore,
        clock: Callable[[], int] = now_epoch,
        *,
        farm_scope: FarmScope,
    ) -> None:
        self.store = store
        self.farm_scope = farm_scope
        self.clock = clock

    def list_harvests(self, filters: HarvestFilters) -> Page[HarvestRead]:
        harvests, total = self.store.list_harvests(
            farm_scope=self.farm_scope,
            limit=filters.limit,
            offset=filters.offset,
            farm_id=filters.farm_id,
            crop_id=filters.crop_id,
            quality_grade_id=filters.quality_grade_id,
            harvested_from=filters.harvested_from,
            harvested_to=filters.harvested_to,
            sort=filters.sort,
        )
        return Page[HarvestRead](
            items=[harvest_to_read(harvest) for harvest in harvests],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_harvest(self, harvest_id: int) -> HarvestRead:
        harvest = self.store.get_harvest(harvest_id, farm_scope=self.farm_scope)
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest_to_read(harvest)

    def create_harvest(self, data: HarvestCreate) -> HarvestRead:
        values = data.model_dump()
        now = self.clock()
        _ensure_harvested_before(values["harvested_at"], now)
        self._ensure_references_exist(values)
        harvest = self.store.add_harvest(
            {**values, "created_at": now, "updated_at": now},
            farm_scope=self.farm_scope,
        )
        if harvest is None:
            raise UnprocessableError(
                "Some referenced resources do not exist.",
                [
                    {
                        "field": "body.farm_id",
                        "message": "Farm does not exist.",
                    }
                ],
            )
        return harvest_to_read(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        current = self.store.get_harvest(harvest_id, farm_scope=self.farm_scope)
        if current is None:
            raise _not_found(harvest_id)
        values = data.model_dump(exclude_unset=True)
        if "harvested_at" in values:
            _ensure_harvested_before(values["harvested_at"], current.created_at)
        self._ensure_references_exist(values)
        values["updated_at"] = self.clock()
        harvest = self.store.update_harvest(
            harvest_id, values, farm_scope=self.farm_scope
        )
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest_to_read(harvest)

    def delete_harvest(self, harvest_id: int) -> None:
        deleted = self.store.soft_delete_harvest(
            harvest_id,
            self.clock(),
            farm_scope=self.farm_scope,
        )

        if not deleted:
            raise _not_found(harvest_id)

    def _reference_exists(self, kind: str, ref_id: int) -> bool:
        if (
            kind == "farm"
            and self.farm_scope is not None
            and ref_id not in self.farm_scope
        ):
            return False

        return self.store.reference_exists(kind, ref_id)

    def _ensure_references_exist(self, values: dict[str, Any]) -> None:
        problems = [
            {"field": f"body.{field}", "message": f"{label} does not exist."}
            for field, (kind, label) in REFERENCE_FIELDS.items()
            if field in values and not self._reference_exists(kind, values[field])
        ]
        if problems:
            raise UnprocessableError(
                "Some referenced resources do not exist.", problems
            )


def _ensure_harvested_before(harvested_at: int, logged_at: int) -> None:
    if harvested_at > logged_at:
        raise UnprocessableError(
            "A harvest can't be later than the time it was logged.",
            [
                {
                    "field": "body.harvested_at",
                    "message": "Must not be in the future or after created_at.",
                }
            ],
        )


def _not_found(harvest_id: int) -> NotFoundError:
    return NotFoundError(f"Harvest {harvest_id} does not exist.")
