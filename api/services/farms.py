from typing import Any, Protocol

from api.errors import ConflictError, InvalidReferenceError, NotFoundError
from api.models import City, CommonColumns, Farm, GrowingSystemType, InfrastructureType
from api.pagination import PageParams
from api.schemas.common import ErrorDetail, Page
from api.schemas.farms import FarmCreate, FarmFilters, FarmOut, FarmUpdate


class FarmStore(Protocol):
    def list(
        self, filters: FarmFilters, page: PageParams
    ) -> tuple[list[Farm], int]: ...
    def get(self, farm_id: int) -> Farm | None: ...
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...
    def reference_exists(self, model: type[CommonColumns], ref_id: int) -> bool: ...
    def add(self, farm: Farm) -> None: ...
    def mark_deleted(self, farm: Farm) -> None: ...
    def mark_sensors_deleted(self, farm_id: int) -> None: ...
    def commit(self) -> None: ...


# (field in our data, field name the client sees, model,
# label in messages)
_REFERENCES = (
    ("city_id", "location.city_id", City, "City"),
    (
        "infrastructure_type_id",
        "infrastructure_type_id",
        InfrastructureType,
        "Infrastructure type",
    ),
    (
        "growing_system_type_id",
        "growing_system_type_id",
        GrowingSystemType,
        "Growing system type",
    ),
)


def _get_or_404(store: FarmStore, farm_id: int) -> Farm:
    farm = store.get(farm_id)
    if farm is None:
        raise NotFoundError(f"Farm {farm_id} not found")
    return farm


def _check_name(store: FarmStore, name: str, exclude_id: int | None = None):
    if store.name_taken(name, exclude_id=exclude_id):
        raise ConflictError(
            f"A farm named '{name}' already exists",
            details=[ErrorDetail(field="name", message="Already taken")],
        )


def _check_references(store: FarmStore, values: dict[str, Any]):
    for key, field, model, label in _REFERENCES:
        ref_id = values.get(key)
        if ref_id is not None and not store.reference_exists(model, ref_id):
            raise InvalidReferenceError(
                f"{label} {ref_id} does not exist",
                details=[ErrorDetail(field=field, message="Does not exist")],
            )


def list_farms(store: FarmStore, filters: FarmFilters, page: PageParams):
    farms, total = store.list(filters, page)
    return Page[FarmOut](
        items=[FarmOut.from_model(farm) for farm in farms],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


def get_farm(store: FarmStore, farm_id: int):
    return FarmOut.from_model(_get_or_404(store, farm_id))


def create_farm(store: FarmStore, data: FarmCreate):
    _check_name(store, data.name)
    _check_references(
        store,
        {
            "city_id": data.location.city_id,
            "infrastructure_type_id": data.infrastructure_type_id,
            "growing_system_type_id": data.growing_system_type_id,
        },
    )
    farm = Farm(
        name=data.name,
        street_address=data.location.street_address,
        city_id=data.location.city_id,
        latitude=data.location.latitude,
        longitude=data.location.longitude,
        infrastructure_type_id=data.infrastructure_type_id,
        growing_system_type_id=data.growing_system_type_id,
        floor_area_sq_m=data.floor_area_sq_m,
        growing_beds=data.growing_beds,
    )
    store.add(farm)
    store.commit()
    return get_farm(store, farm.id)


def update_farm(store: FarmStore, farm_id: int, data: FarmUpdate):
    farm = _get_or_404(store, farm_id)

    changes = data.model_dump(exclude_unset=True)
    changes.update(changes.pop("location", {}))

    if "name" in changes:
        _check_name(store, changes["name"], exclude_id=farm.id)
    _check_references(store, changes)

    for field, value in changes.items():
        setattr(farm, field, value)
    store.commit()
    return get_farm(store, farm_id)


def delete_farm(store: FarmStore, farm_id: int):
    farm = _get_or_404(store, farm_id)
    store.mark_deleted(farm)
    store.mark_sensors_deleted(farm.id)
    store.commit()
