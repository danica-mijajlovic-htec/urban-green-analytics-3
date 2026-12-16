from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.pagination import PageParams
from api.schemas.common import ErrorDetail, Page
from api.schemas.farms import FarmCreate, FarmFilters, FarmOut, FarmUpdate


class FarmStore(Protocol):
    def list(self, filters: FarmFilters, page: PageParams) -> tuple[list[Any], int]: ...
    def get(self, farm_id: int) -> Any | None: ...
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...
    def reference_exists(self, kind: str, ref_id: int) -> bool: ...
    def create(self, values: dict[str, Any]) -> int: ...
    def update(self, farm_id: int, changes: dict[str, Any]) -> None: ...
    def mark_deleted(self, farm_id: int) -> None: ...
    def mark_sensors_deleted(self, farm_id: int) -> None: ...
    def commit(self) -> None: ...


# (key in our data, field the client sees, reference kind, label)
_REFERENCES = (
    ("city_id", "location.city_id", "city", "City"),
    (
        "infrastructure_type_id",
        "infrastructure_type_id",
        "infrastructure_type",
        "Infrastructure type",
    ),
    (
        "growing_system_type_id",
        "growing_system_type_id",
        "growing_system_type",
        "Growing system type",
    ),
)


def _flatten(values: dict[str, Any]) -> dict[str, Any]:
    flat = dict(values)
    flat.update(flat.pop("location", None) or {})
    return flat


def _get_or_404(store: FarmStore, farm_id: int) -> Any:
    farm = store.get(farm_id)
    if farm is None:
        raise NotFoundError(f"Farm {farm_id} not found.")
    return farm


def _check_name(store: FarmStore, name: str, exclude_id: int | None = None) -> None:
    if store.name_taken(name, exclude_id=exclude_id):
        raise ConflictError(
            f"A farm named '{name}' already exists.",
            details=[ErrorDetail(field="name", message="Already taken.")],
        )


def _check_references(store: FarmStore, values: dict[str, Any]) -> None:
    for key, field, kind, label in _REFERENCES:
        ref_id = values.get(key)
        if ref_id is not None and not store.reference_exists(kind, ref_id):
            raise InvalidReferenceError(
                f"{label} {ref_id} does not exist.",
                details=[ErrorDetail(field=field, message="Does not exist.")],
            )


def list_farms(
    store: FarmStore, filters: FarmFilters, page: PageParams
) -> Page[FarmOut]:
    farms, total = store.list(filters, page)
    return Page[FarmOut](
        items=[FarmOut.from_model(farm) for farm in farms],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


def get_farm(store: FarmStore, farm_id: int) -> FarmOut:
    return FarmOut.from_model(_get_or_404(store, farm_id))


def create_farm(store: FarmStore, data: FarmCreate) -> FarmOut:
    values = _flatten(data.model_dump())
    _check_name(store, values["name"])
    _check_references(store, values)
    farm_id = store.create(values)
    store.commit()
    return get_farm(store, farm_id)


def update_farm(store: FarmStore, farm_id: int, data: FarmUpdate) -> FarmOut:
    _get_or_404(store, farm_id)
    changes = _flatten(data.model_dump(exclude_unset=True))
    if "name" in changes:
        _check_name(store, changes["name"], exclude_id=farm_id)
    _check_references(store, changes)
    store.update(farm_id, changes)
    store.commit()
    return get_farm(store, farm_id)


def delete_farm(store: FarmStore, farm_id: int) -> None:
    """Soft-delete the farm and its sensors. Harvests are kept."""
    _get_or_404(store, farm_id)
    store.mark_deleted(farm_id)
    store.mark_sensors_deleted(farm_id)
    store.commit()
