import time
from typing import Literal, Protocol

from api.data_access.models.farm import Farm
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

    def list_farms(
        self,
        *,
        limit: int,
        offset: int,
        name: str | None = None,
        city_id: int | None = None,
        infrastructure_type_id: int | None = None,
        growing_system_type_id: int | None = None,
    ) -> tuple[list[Farm], int]: ...

    def get_farm(self, farm_id: int, for_update: bool = False) -> Farm | None: ...

    def reference_exists(self, kind: ReferenceKind, reference_id: int) -> bool: ...

    def create_farm(self, data: dict[str, object], now: int) -> Farm: ...

    def update_farm(
        self, farm_id: int, changes: dict[str, object], now: int
    ) -> Farm: ...

    def farm_has_sensors(self, farm_id: int) -> bool: ...

    def farm_has_user_permissions(self, farm_id: int) -> bool: ...

    def delete_farm(self, farm_id: int, now: int) -> None: ...

    def commit(self) -> None: ...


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
) -> Farm:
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
    rows, total = store.list_farms(
        limit=filters.limit,
        offset=filters.offset,
        name=filters.name,
        city_id=filters.city_id,
        infrastructure_type_id=filters.infrastructure_type_id,
        growing_system_type_id=filters.growing_system_type_id,
    )

    items = [FarmResponse.model_validate(row) for row in rows]

    return PaginatedResponse[FarmResponse](
        items=items,
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_farm(store: FarmStore, farm_id: int) -> FarmResponse:
    farm = _require_farm(store, farm_id)
    return FarmResponse.model_validate(farm)


def create_farm(
    store: FarmStore,
    data: FarmCreate,
) -> FarmResponse:
    _validate_references(store, data)

    farm = store.create_farm(data.model_dump(), now_epoch())
    response = FarmResponse.model_validate(farm)
    store.commit()

    return response


def update_farm(
    store: FarmStore,
    farm_id: int,
    data: FarmPatch,
) -> FarmResponse:
    _require_farm(store, farm_id, for_update=True)
    _validate_references(store, data)

    farm = store.update_farm(
        farm_id,
        data.model_dump(exclude_unset=True),
        now_epoch(),
    )
    response = FarmResponse.model_validate(farm)
    store.commit()

    return response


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
    store.commit()
