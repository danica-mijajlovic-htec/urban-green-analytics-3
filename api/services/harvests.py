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

    def farm_exists(self, farm_id: int) -> bool: ...

    def crop_exists(self, crop_id: int) -> bool: ...

    def quality_grade_exists(self, quality_grade_id: int) -> bool: ...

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
            sort=filters.sort,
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
        now = self.clock()
        if data.harvested_at > now:
            raise _bad_harvested_at("The harvest time must not be in the future.")
        values = data.model_dump()
        self._ensure_references_exist(values)
        harvest = self.store.add_harvest(
            {**values, "created_at": now, "updated_at": now}
        )
        return HarvestRead.model_validate(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        existing = self.store.get_harvest(harvest_id)
        if existing is None:
            raise _not_found(harvest_id)
        values = data.model_dump(exclude_unset=True)
        if "harvested_at" in values and values["harvested_at"] > existing.created_at:
            raise _bad_harvested_at(
                "The harvest time must not be after the harvest was logged."
            )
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
        checks = [
            ("farm_id", "Farm", self.store.farm_exists),
            ("crop_id", "Crop", self.store.crop_exists),
            ("quality_grade_id", "Quality grade", self.store.quality_grade_exists),
        ]
        for field, label, exists in checks:
            if field in values and not exists(values[field]):
                raise UnprocessableError(
                    f"{label} {values[field]} does not exist.",
                    [{"field": f"body.{field}", "message": "Unknown id."}],
                )


def _not_found(harvest_id: int) -> NotFoundError:
    return NotFoundError(f"Harvest {harvest_id} does not exist.")


def _bad_harvested_at(message: str) -> UnprocessableError:
    return UnprocessableError(
        message, [{"field": "body.harvested_at", "message": message}]
    )
