from collections.abc import Callable
from typing import Any, Protocol

from api.authorization import FarmScope
from api.exceptions import ForbiddenError, NotFoundError, UnprocessableError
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
        limit: int,
        offset: int,
        farm_id: int | None,
        crop_id: int | None,
        quality_grade_id: int | None,
        harvested_from: int | None,
        harvested_to: int | None,
        sort: str,
    ) -> tuple[list[Any], int]: ...
    def get_harvest(self, harvest_id: int) -> Any | None: ...
    def reference_exists(self, kind: str, ref_id: int) -> bool: ...
    def add_harvest(self, values: dict[str, Any]) -> Any: ...
    def update_harvest(self, harvest_id: int, values: dict[str, Any]) -> Any | None: ...
    def soft_delete_harvest(self, harvest_id: int, now: int) -> None: ...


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
        writable: FarmScope,
    ) -> None:
        self.store = store
        self.clock = clock
        # The farms where the caller may create, change or delete.
        self.writable = writable

    def list_harvests(self, filters: HarvestFilters) -> Page[HarvestRead]:
        harvests, total = self.store.list_harvests(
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
        harvest = self.store.get_harvest(harvest_id)
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest_to_read(harvest)

    def create_harvest(self, data: HarvestCreate) -> HarvestRead:
        values = data.model_dump()
        now = self.clock()
        _ensure_harvested_before(values["harvested_at"], now)
        self._ensure_references_exist(values)
        self._ensure_writable(values["farm_id"])
        harvest = self.store.add_harvest(
            {**values, "created_at": now, "updated_at": now}
        )
        return harvest_to_read(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        current = self.store.get_harvest(harvest_id)
        if current is None:
            raise _not_found(harvest_id)
        self._ensure_writable(current.farm_id)
        values = data.model_dump(exclude_unset=True)
        if "harvested_at" in values:
            _ensure_harvested_before(values["harvested_at"], current.created_at)
        self._ensure_references_exist(values)
        if "farm_id" in values:
            # Moving needs write access on the new farm too.
            self._ensure_writable(values["farm_id"])
        values["updated_at"] = self.clock()
        harvest = self.store.update_harvest(harvest_id, values)
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest_to_read(harvest)

    def delete_harvest(self, harvest_id: int) -> None:
        current = self.store.get_harvest(harvest_id)
        if current is None:
            raise _not_found(harvest_id)
        self._ensure_writable(current.farm_id)
        self.store.soft_delete_harvest(harvest_id, self.clock())

    def _ensure_writable(self, farm_id: int) -> None:
        # Only reached for a farm the caller can see, so a 403 here
        # reveals nothing they don't already know.
        if not self.writable.includes(farm_id):
            raise ForbiddenError(
                "Your roles don't allow changing harvests on this farm."
            )

    def _ensure_references_exist(self, values: dict[str, Any]) -> None:
        problems = [
            {"field": f"body.{field}", "message": f"{label} does not exist."}
            for field, (kind, label) in REFERENCE_FIELDS.items()
            if field in values and not self.store.reference_exists(kind, values[field])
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
