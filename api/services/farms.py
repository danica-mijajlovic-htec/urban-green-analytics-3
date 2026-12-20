from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.farms import (
    FarmCreate,
    FarmFilters,
    FarmLocation,
    FarmRead,
    FarmUpdate,
)
from api.schemas.pagination import Page
from api.schemas.reference import CityRead, IdName
from api.services.access import Action, CurrentUser, Resource
from api.services.clock import now_epoch

# request field -> (kind understood by the store, label for messages)
REFERENCE_FIELDS = {
    "city_id": ("city", "City"),
    "infrastructure_type_id": ("infrastructure_type", "Infrastructure type"),
    "growing_system_type_id": ("growing_system_type", "Growing system type"),
}


class FarmStore(Protocol):
    def list_farms(
        self,
        *,
        limit: int,
        offset: int,
        city_id: int | None,
        infrastructure_type_id: int | None,
        growing_system_type_id: int | None,
        name: str | None,
        farm_ids: frozenset[int] | None,
    ) -> tuple[list[Any], int]: ...

    def get_farm(
        self, farm_id: int, *, farm_ids: frozenset[int] | None
    ) -> Any | None: ...

    def find_farm_by_name(self, name: str) -> Any | None: ...

    def reference_exists(self, kind: str, ref_id: int) -> bool: ...

    def add_farm(self, values: dict[str, Any]) -> Any: ...

    def update_farm(self, farm_id: int, values: dict[str, Any]) -> Any | None: ...

    def soft_delete_farm(self, farm_id: int, now: int) -> None:
        """Soft-delete the farm and its sensors in one transaction."""


def farm_to_read(farm: Any) -> FarmRead:
    """The client's view of a farm, not the table's layout."""
    return FarmRead(
        id=farm.id,
        name=farm.name,
        location=FarmLocation(
            street_address=farm.street_address,
            city=CityRead.model_validate(farm.city),
            latitude=farm.latitude,
            longitude=farm.longitude,
        ),
        infrastructure_type=IdName.model_validate(farm.infrastructure_type),
        growing_system_type=IdName.model_validate(farm.growing_system_type),
        floor_area_sq_m=farm.floor_area_sq_m,
        growing_beds=farm.growing_beds,
        created_at=farm.created_at,
        updated_at=farm.updated_at,
    )


class FarmService:
    def __init__(
        self,
        store: FarmStore,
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
        return self.user.farms_for(Resource.FARMS, action)

    def list_farms(self, filters: FarmFilters) -> Page[FarmRead]:
        farms, total = self.store.list_farms(
            limit=filters.limit,
            offset=filters.offset,
            city_id=filters.city_id,
            infrastructure_type_id=filters.infrastructure_type_id,
            growing_system_type_id=filters.growing_system_type_id,
            name=filters.name,
            farm_ids=self._farms(Action.READ),
        )
        return Page[FarmRead](
            items=[farm_to_read(farm) for farm in farms],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_farm(self, farm_id: int) -> FarmRead:
        farm = self.store.get_farm(farm_id, farm_ids=self._farms(Action.READ))
        if farm is None:
            raise _not_found(farm_id)
        return farm_to_read(farm)

    def create_farm(self, data: FarmCreate) -> FarmRead:
        values = data.model_dump()
        self._ensure_references_exist(values)
        self._ensure_name_is_free(data.name)
        now = self.clock()
        farm = self.store.add_farm({**values, "created_at": now, "updated_at": now})
        return farm_to_read(farm)

    def update_farm(self, farm_id: int, data: FarmUpdate) -> FarmRead:
        if self.store.get_farm(farm_id, farm_ids=self._farms(Action.WRITE)) is None:
            raise _not_found(farm_id)
        values = data.model_dump(exclude_unset=True)
        self._ensure_references_exist(values)
        if "name" in values:
            self._ensure_name_is_free(values["name"], own_id=farm_id)
        values["updated_at"] = self.clock()
        farm = self.store.update_farm(farm_id, values)
        if farm is None:
            raise _not_found(farm_id)
        return farm_to_read(farm)

    def delete_farm(self, farm_id: int) -> None:
        if self.store.get_farm(farm_id, farm_ids=self._farms(Action.WRITE)) is None:
            raise _not_found(farm_id)
        self.store.soft_delete_farm(farm_id, self.clock())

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

    def _ensure_name_is_free(self, name: str, own_id: int | None = None) -> None:
        existing = self.store.find_farm_by_name(name)
        if existing is None or existing.id == own_id:
            return
        holder = "a deleted farm" if existing.is_deleted else "another farm"
        raise ConflictError(
            f"The name '{name}' is already used by {holder}.",
            [{"field": "body.name", "message": "Name already in use."}],
        )


def _not_found(farm_id: int) -> NotFoundError:
    return NotFoundError(f"Farm {farm_id} does not exist.")
