import time
from typing import Literal, Protocol

from api.errors import ApplicationError, ErrorCode
from api.schemas.common import PaginatedResponse
from api.schemas.farms import (
    FarmCreate,
    FarmFilters,
    FarmPatch,
    FarmResponse,
)

ReferenceKind = Literal[
    "city",
    "infrastructure_type",
    "growing_system_type",
]


class FarmStore(Protocol):
    """Define the data access contract for farms."""

    def list_farms(self, filters: FarmFilters) -> tuple[list[FarmResponse], int]: ...

    def get_farm(
        self, farm_id: int, for_update: bool = False
    ) -> FarmResponse | None: ...

    def reference_exists(self, kind: ReferenceKind, reference_id: int) -> bool: ...

    def create_farm(self, data: FarmCreate, now: int) -> FarmResponse: ...

    def update_farm(self, farm_id: int, data: FarmPatch, now: int) -> FarmResponse: ...

    def farm_has_sensors(self, farm_id: int) -> bool: ...

    def farm_has_user_permissions(self, farm_id: int) -> bool: ...

    def delete_farm(self, farm_id: int, now: int) -> None: ...


def now_epoch() -> int:
    """Return the current Unix timestamp in seconds."""
    return int(time.time())


def _validate_references(
    store: FarmStore,
    data: FarmCreate | FarmPatch,
) -> None:
    references = (
        ("city", data.city_id),
        ("infrastructure_type", data.infrastructure_type_id),
        ("growing_system_type", data.growing_system_type_id),
    )

    for kind, reference_id in references:
        if reference_id is not None and not store.reference_exists(kind, reference_id):
            raise ApplicationError(
                ErrorCode.INVALID_REFERENCE,
                f"{kind}_id does not reference an active resource.",
            )


def _require_farm(
    store: FarmStore,
    farm_id: int,
    for_update: bool = False,
) -> FarmResponse:
    farm = store.get_farm(farm_id, for_update=for_update)

    if farm is None:
        raise ApplicationError(
            ErrorCode.RESOURCE_NOT_FOUND,
            "Farm was not found.",
        )

    return farm


def list_farms(
    store: FarmStore,
    filters: FarmFilters,
) -> PaginatedResponse[FarmResponse]:
    items, total = store.list_farms(filters)

    return PaginatedResponse[FarmResponse](
        items=items,
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_farm(store: FarmStore, farm_id: int) -> FarmResponse:
    return _require_farm(store, farm_id)


def create_farm(
    store: FarmStore,
    data: FarmCreate,
) -> FarmResponse:
    _validate_references(store, data)

    return store.create_farm(data, now_epoch())


def update_farm(
    store: FarmStore,
    farm_id: int,
    data: FarmPatch,
) -> FarmResponse:
    _require_farm(store, farm_id, for_update=True)
    _validate_references(store, data)

    return store.update_farm(farm_id, data, now_epoch())


def delete_farm(store: FarmStore, farm_id: int) -> None:
    _require_farm(store, farm_id, for_update=True)

    if store.farm_has_sensors(farm_id):
        raise ApplicationError(
            ErrorCode.RESOURCE_IN_USE,
            "Farm has active sensors.",
        )

    if store.farm_has_user_permissions(farm_id):
        raise ApplicationError(
            ErrorCode.RESOURCE_IN_USE,
            "Farm has active user permissions.",
        )

    store.delete_farm(farm_id, now_epoch())
