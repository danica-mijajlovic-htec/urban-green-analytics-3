from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import ForbiddenError, NotFoundError, UnprocessableError
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestRead,
    HarvestReference,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.services.access import Action, CurrentUser, Resource
from api.services.clock import now_epoch

REFERENCE_FIELDS = {
    "farm_id": ("farm", "Farm"),
    "crop_id": ("crop", "Crop"),
    "quality_grade_id": ("quality_grade", "Quality grade"),
}
NOT_YOUR_FARM = "None of your roles allows changing harvests on that farm."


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
        farm_ids: frozenset[int] | None,
    ) -> tuple[list[Any], int]: ...
    def get_harvest(
        self, harvest_id: int, *, farm_ids: frozenset[int] | None
    ) -> Any | None: ...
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
    """Harvests, scoped to the farms the user has a role on.

    Reading follows the farms the user may read. Writing needs the farm
    the harvest is on, and any farm it moves to, to be one the user may
    write on. A harvest the user can't see gets 404, like a missing one.
    A harvest the user can see but not change gets 403, since there is
    nothing left to hide.
    """

    def __init__(
        self,
        store: HarvestStore,
        *,
        user: CurrentUser,
        clock: Callable[[], int] = now_epoch,
    ) -> None:
        self.store = store
        self.user = user
        self.clock = clock

    def _farms(self, action: Action) -> frozenset[int] | None:
        """The farms the user may do the action on;
        None means every farm."""
        return self.user.farms_for(Resource.HARVESTS, action)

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
            farm_ids=self._farms(Action.READ),
        )
        return Page[HarvestRead](
            items=[harvest_to_read(harvest) for harvest in harvests],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_harvest(self, harvest_id: int) -> HarvestRead:
        return harvest_to_read(self._visible_harvest(harvest_id))

    def create_harvest(self, data: HarvestCreate) -> HarvestRead:
        values = data.model_dump()
        now = self.clock()
        _ensure_harvested_before(values["harvested_at"], now)
        self._ensure_may_write_on(values["farm_id"])
        self._ensure_references_exist(values)
        harvest = self.store.add_harvest(
            {**values, "created_at": now, "updated_at": now}
        )
        return harvest_to_read(harvest)

    def update_harvest(self, harvest_id: int, data: HarvestUpdate) -> HarvestRead:
        current = self._visible_harvest(harvest_id)
        self._ensure_may_change(current)
        values = data.model_dump(exclude_unset=True)
        if "farm_id" in values:
            # Moving a harvest needs the right to
            # write on the new farm too.
            self._ensure_may_write_on(values["farm_id"])
        if "harvested_at" in values:
            _ensure_harvested_before(values["harvested_at"], current.created_at)
        self._ensure_references_exist(values)
        values["updated_at"] = self.clock()
        harvest = self.store.update_harvest(harvest_id, values)
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest_to_read(harvest)

    def delete_harvest(self, harvest_id: int) -> None:
        current = self._visible_harvest(harvest_id)
        self._ensure_may_change(current)
        self.store.soft_delete_harvest(harvest_id, self.clock())

    def _visible_harvest(self, harvest_id: int) -> Any:
        """The harvest if the user may read it,
        else the 404 of a missing one."""
        harvest = self.store.get_harvest(harvest_id, farm_ids=self._farms(Action.READ))
        if harvest is None:
            raise _not_found(harvest_id)
        return harvest

    def _ensure_may_change(self, harvest: Any) -> None:
        if not _allows(self._farms(Action.WRITE), harvest.farm_id):
            raise ForbiddenError(NOT_YOUR_FARM)

    def _ensure_may_write_on(self, farm_id: int) -> None:
        """Refuse a farm the user may not write harvests on.

        A farm the user can't even read gets the same 422 as a farm that
        doesn't exist. A farm they can read gets 403.
        """
        if _allows(self._farms(Action.WRITE), farm_id):
            return
        if _allows(self._farms(Action.READ), farm_id):
            raise ForbiddenError(NOT_YOUR_FARM)
        raise UnprocessableError(
            "Some referenced resources do not exist.",
            [{"field": "body.farm_id", "message": "Farm does not exist."}],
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


def _allows(farms: frozenset[int] | None, farm_id: int) -> bool:
    return farms is None or farm_id in farms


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
