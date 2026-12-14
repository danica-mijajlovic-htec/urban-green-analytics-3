from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import NotFoundError, UnknownReferenceError
from api.schemas.farm import FarmCreate, FarmResponse, FarmUpdate
from api.schemas.pagination import Page, PageParams
from api.schemas.reference import CityResponse


class FarmData(Protocol):
    def list_farms(
        self, limit: int, offset: int, city_id: int | None
    ) -> tuple[Sequence[Any], int]: ...
    def get_farm(self, farm_id: int) -> Any | None: ...
    def city_exists(self, city_id: int) -> bool: ...
    def find_infrastructure_type_id(self, name: str) -> int | None: ...
    def find_growing_system_type_id(self, name: str) -> int | None: ...
    def add_farm(self, values: dict[str, Any]) -> Any: ...
    def update_farm(self, farm: Any, changes: dict[str, Any]) -> Any: ...
    def delete_farm(self, farm: Any) -> None: ...


def to_response(farm: Any) -> FarmResponse:
    return FarmResponse(
        id=farm.id,
        name=farm.name,
        street_address=farm.street_address,
        city=CityResponse.model_validate(farm.city),
        latitude=farm.latitude,
        longitude=farm.longitude,
        infrastructure_type=farm.infrastructure_type.name,
        growing_system_type=farm.growing_system_type.name,
        floor_area_sq_m=farm.floor_area_sq_m,
        growing_beds=farm.growing_beds,
        created_at=farm.created_at,
        updated_at=farm.updated_at,
    )


def _check_city(data: FarmData, city_id: int) -> None:
    if not data.city_exists(city_id):
        raise UnknownReferenceError(f"City {city_id} does not exist.")


def _to_columns(data: FarmData, values: dict[str, Any]) -> dict[str, Any]:
    """Check the references and swap type names for their ids."""
    if "city_id" in values:
        _check_city(data, values["city_id"])

    if "infrastructure_type" in values:
        name = values.pop("infrastructure_type")
        type_id = data.find_infrastructure_type_id(name)
        if type_id is None:
            raise UnknownReferenceError(f"Infrastructure type '{name}' does not exist.")
        values["infrastructure_type_id"] = type_id

    if "growing_system_type" in values:
        name = values.pop("growing_system_type")
        type_id = data.find_growing_system_type_id(name)
        if type_id is None:
            raise UnknownReferenceError(f"Growing system type '{name}' does not exist.")
        values["growing_system_type_id"] = type_id

    return values


def _existing_farm(data: FarmData, farm_id: int) -> Any:
    farm = data.get_farm(farm_id)
    if farm is None:
        raise NotFoundError(f"Farm {farm_id} does not exist.")
    return farm


def list_farms(
    data: FarmData, params: PageParams, city_id: int | None
) -> Page[FarmResponse]:
    if city_id is not None:
        _check_city(data, city_id)
    rows, total = data.list_farms(params.limit, params.offset, city_id)
    return Page(
        items=[to_response(farm) for farm in rows],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def get_farm(data: FarmData, farm_id: int) -> FarmResponse:
    return to_response(_existing_farm(data, farm_id))


def create_farm(data: FarmData, body: FarmCreate) -> FarmResponse:
    farm = data.add_farm(_to_columns(data, body.model_dump()))
    return to_response(farm)


def update_farm(data: FarmData, farm_id: int, body: FarmUpdate) -> FarmResponse:
    farm = _existing_farm(data, farm_id)
    changes = _to_columns(data, body.model_dump(exclude_unset=True))
    return to_response(data.update_farm(farm, changes))


def delete_farm(data: FarmData, farm_id: int) -> None:
    data.delete_farm(_existing_farm(data, farm_id))
