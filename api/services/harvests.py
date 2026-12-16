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
        sort_by: str,
        descending: bool,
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
            sort_by=filters.sort_by,
            descending=filters.order == "desc",
        )
        return Page[HarvestRead](
            items=[HarvestRead.model_validate(h) for h in harvests],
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
        problems = []
        if data.harvested_at > now:
            problems.append(
                {
                    "field": "body.harvested_at",
                    "message": "Cannot be in the future.",
                }
            )
        if not self.store.farm_exists(data.farm_id):
            problems.append({"field": "body.farm_id", "message": "Unknown farm."})
        if not self.store.crop_exists(data.crop_id):
            problems.append({"field": "body.crop_id", "message": "Unknown crop."})
        if not self.store.quality_grade_exists(data.quality_grade_id):
            problems.append(
                {
                    "field": "body.quality_grade_id",
                    "message": "Unknown quality grade.",
                }
            )
        if problems:
            raise UnprocessableError("The harvest is not valid.", problems)
        harvest = self.store.add_harvest(
            {**data.model_dump(), "created_at": now, "updated_at": now}
        )
        return HarvestRead.model_validate(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        current = self.store.get_harvest(harvest_id)
        if current is None:
            raise _not_found(harvest_id)
        values = data.model_dump(exclude_unset=True)
        grade_id = values.get("quality_grade_id")
        if grade_id is not None and not self.store.quality_grade_exists(grade_id):
            raise UnprocessableError(
                f"Quality grade {grade_id} does not exist.",
                [{"field": "body.quality_grade_id", "message": "Unknown id."}],
            )
        # The database requires harvested_at <= created_at.
        #  created_at is never later than now, so this
        #  also rejects the future.
        if "harvested_at" in values and values["harvested_at"] > current.created_at:
            raise UnprocessableError(
                "A harvest cannot be later than the moment it was logged.",
                [
                    {
                        "field": "body.harvested_at",
                        "message": "Cannot be later than created_at.",
                    }
                ],
            )
        values["updated_at"] = self.clock()
        harvest = self.store.update_harvest(harvest_id, values)
        if harvest is None:
            raise _not_found(harvest_id)
        return HarvestRead.model_validate(harvest)

    def delete_harvest(self, harvest_id: int) -> None:
        if self.store.get_harvest(harvest_id) is None:
            raise _not_found(harvest_id)
        self.store.soft_delete_harvest(harvest_id, self.clock())


def _not_found(harvest_id: int) -> NotFoundError:
    return NotFoundError(f"Harvest {harvest_id} does not exist.")
