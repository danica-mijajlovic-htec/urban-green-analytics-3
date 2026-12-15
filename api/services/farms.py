from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.schemas.farms import FarmCreate, FarmListParams, FarmUpdate
from api.services import clock
from api.services.pagination import build_page


class FarmStore(Protocol):
    def list_farms(
        self, limit: int, offset: int, city_id: int | None
    ) -> tuple[Sequence[Any], int]: ...
    def get_farm(self, farm_id: int) -> Any | None: ...
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...
    def city_exists(self, city_id: int) -> bool: ...
    def infrastructure_type_exists(self, type_id: int) -> bool: ...
    def growing_system_type_exists(self, type_id: int) -> bool: ...
    def create_farm(self, values: dict[str, Any]) -> int: ...
    def update_farm(self, farm_id: int, changes: dict[str, Any]) -> None: ...
    def delete_farm(self, farm_id: int, now: int) -> None: ...


def _check_name_is_free(store: FarmStore, name: str, exclude_id: int | None = None):
    if store.name_taken(name, exclude_id):
        raise ConflictError(
            f"A farm named '{name}' already exists. "
            "Names stay reserved after a farm is deleted."
        )


def _check_references(store: FarmStore, values: dict[str, Any]):
    checks = {
        "city_id": (store.city_exists, "City"),
        "infrastructure_type_id": (
            store.infrastructure_type_exists,
            "Infrastructure type",
        ),
        "growing_system_type_id": (
            store.growing_system_type_exists,
            "Growing system type",
        ),
    }
    for field, (exists, label) in checks.items():
        if field in values and not exists(values[field]):
            raise InvalidReferenceError(f"{label} {values[field]} does not exist")


def list_farms(store: FarmStore, params: FarmListParams):
    items, total = store.list_farms(params.limit, params.offset, params.city_id)
    return build_page(items, total, params)


def get_farm(store: FarmStore, farm_id: int):
    farm = store.get_farm(farm_id)
    if farm is None:
        raise NotFoundError(f"Farm {farm_id} not found")
    return farm


def create_farm(store: FarmStore, data: FarmCreate):
    values = data.model_dump()
    _check_name_is_free(store, data.name)
    _check_references(store, values)
    now = clock.now()
    farm_id = store.create_farm({**values, "created_at": now, "updated_at": now})
    return get_farm(store, farm_id)


def update_farm(store: FarmStore, farm_id: int, data: FarmUpdate):
    get_farm(store, farm_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes:
        _check_name_is_free(store, changes["name"], exclude_id=farm_id)
    _check_references(store, changes)
    store.update_farm(farm_id, {**changes, "updated_at": clock.now()})
    return get_farm(store, farm_id)


def delete_farm(store: FarmStore, farm_id: int):
    get_farm(store, farm_id)
    store.delete_farm(farm_id, clock.now())
