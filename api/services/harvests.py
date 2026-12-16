from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import NotFoundError, UnprocessableError
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestRead,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.services.clock import now_epoch

REFERENCE_FIELDS = {
    "farm_id": ("farm", "Farm"),
    "crop_id": ("crop", "Crop"),
    "quality_grade_id": ("quality_grade", "Quality grade"),
}
IN_THE_FUTURE = "Harvest time cannot be in the future."
AFTER_LOGGED = "Harvest time cannot be after the time the entry was logged."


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


class HarvestService:
    def __init__(
        self, store: HarvestStore, clock: Callable[[], int] = now_epoch
    ) -> None:
        self.store = store
        self.clock = clock

    def list_harvests(self, filters: HarvestFilters) -> Page[HarvestRead]:
        harvests, total = self.store.list_harvests(
            limit=filters.limit,
            offset=filters.offset,
            farm_id=filters.farm_id,
            crop_id=filters.crop_id,
            quality_grade_id=filters.quality_grade_id,
            harvested_from=filters.harvested_from,
            harvested_to=filters.harvested_to,
            sort=filters.sort.value,
        )
        return Page[HarvestRead](
            items=[HarvestRead.model_validate(harvest) for harvest in harvests],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_harvest(self, harvest_id: int) -> HarvestRead:
        harvest = self.store.get_harvest(harvest_id)
        if harvest is None:
            raise _not_found(harvest_id)
        return HarvestRead.model_validate(harvest)

    def create_harvest(self, data: HarvestCreate) -> HarvestRead:
        values = data.model_dump()
        now = self.clock()
        _ensure_not_after(values["harvested_at"], now, IN_THE_FUTURE)
        self._ensure_references_exist(values)
        harvest = self.store.add_harvest(
            {**values, "created_at": now, "updated_at": now}
        )
        return HarvestRead.model_validate(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        current = self.store.get_harvest(harvest_id)
        if current is None:
            raise _not_found(harvest_id)
        values = data.model_dump(exclude_unset=True)
        if "harvested_at" in values:
            # the table requires harvested_at <= created_at
            _ensure_not_after(values["harvested_at"], current.created_at, AFTER_LOGGED)
        self._ensure_references_exist(values)
        values["updated_at"] = self.clock()
        harvest = self.store.update_harvest(harvest_id, values)
        if harvest is None:
            raise _not_found(harvest_id)
        return HarvestRead.model_validate(harvest)

    def delete_harvest(self, harvest_id: int) -> None:
        if self.store.get_harvest(harvest_id) is None:
            raise _not_found(harvest_id)
        self.store.soft_delete_harvest(harvest_id, self.clock())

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


def _ensure_not_after(harvested_at: int, limit: int, message: str) -> None:
    if harvested_at > limit:
        raise UnprocessableError(
            message, [{"field": "body.harvested_at", "message": message}]
        )


def _not_found(harvest_id: int) -> NotFoundError:
    return NotFoundError(f"Harvest {harvest_id} does not exist.")
