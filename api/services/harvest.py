from collections.abc import Sequence
from typing import Any, Protocol

from api.errors import InvalidValueError, NotFoundError, UnknownReferenceError
from api.schemas.harvest import (
    CropSummary,
    HarvestCreate,
    HarvestFilters,
    HarvestResponse,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.schemas.sensor import FarmSummary


class HarvestData(Protocol):
    def list_harvests(
        self,
        *,
        limit: int,
        offset: int,
        sort: str,
        farm_id: int | None = None,
        crop_id: int | None = None,
        quality_grade_id: int | None = None,
        harvested_from: int | None = None,
        harvested_to: int | None = None,
    ) -> tuple[Sequence[Any], int]: ...
    def get_harvest(self, harvest_id: int) -> Any | None: ...
    def farm_exists(self, farm_id: int) -> bool: ...
    def crop_exists(self, crop_id: int) -> bool: ...
    def find_quality_grade_id(self, name: str) -> int | None: ...
    def add_harvest(self, values: dict[str, Any]) -> Any: ...
    def update_harvest(self, harvest: Any, changes: dict[str, Any]) -> Any: ...
    def delete_harvest(self, harvest: Any) -> None: ...


def to_response(harvest: Any) -> HarvestResponse:
    return HarvestResponse(
        id=harvest.id,
        farm=FarmSummary.model_validate(harvest.farm),
        crop=CropSummary.model_validate(harvest.crop),
        quality_grade=harvest.quality_grade.name,
        weight_kg=harvest.weight_kg,
        harvested_at=harvest.harvested_at,
        created_at=harvest.created_at,
        updated_at=harvest.updated_at,
    )


def _check_farm(data: HarvestData, farm_id: int) -> None:
    if not data.farm_exists(farm_id):
        raise UnknownReferenceError(f"Farm {farm_id} does not exist.")


def _check_crop(data: HarvestData, crop_id: int) -> None:
    if not data.crop_exists(crop_id):
        raise UnknownReferenceError(f"Crop {crop_id} does not exist.")


def _grade_id(data: HarvestData, name: str) -> int:
    grade_id = data.find_quality_grade_id(name)
    if grade_id is None:
        raise UnknownReferenceError(f"Quality grade '{name}' does not exist.")
    return grade_id


def _existing_harvest(data: HarvestData, harvest_id: int) -> Any:
    harvest = data.get_harvest(harvest_id)
    if harvest is None:
        raise NotFoundError(f"Harvest {harvest_id} does not exist.")
    return harvest


def list_harvests(data: HarvestData, filters: HarvestFilters) -> Page[HarvestResponse]:
    if filters.farm_id is not None:
        _check_farm(data, filters.farm_id)
    if filters.crop_id is not None:
        _check_crop(data, filters.crop_id)
    grade_id = None
    if filters.quality_grade is not None:
        grade_id = _grade_id(data, filters.quality_grade)
    rows, total = data.list_harvests(
        limit=filters.limit,
        offset=filters.offset,
        sort=filters.sort,
        farm_id=filters.farm_id,
        crop_id=filters.crop_id,
        quality_grade_id=grade_id,
        harvested_from=filters.harvested_from,
        harvested_to=filters.harvested_to,
    )
    return Page(
        items=[to_response(harvest) for harvest in rows],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )


def get_harvest(data: HarvestData, harvest_id: int) -> HarvestResponse:
    return to_response(_existing_harvest(data, harvest_id))


def create_harvest(data: HarvestData, body: HarvestCreate) -> HarvestResponse:
    _check_farm(data, body.farm_id)
    _check_crop(data, body.crop_id)
    values = body.model_dump()
    values["quality_grade_id"] = _grade_id(data, values.pop("quality_grade"))
    return to_response(data.add_harvest(values))


def update_harvest(
    data: HarvestData, harvest_id: int, body: HarvestUpdate
) -> HarvestResponse:
    harvest = _existing_harvest(data, harvest_id)
    changes = body.model_dump(exclude_unset=True)
    if "quality_grade" in changes:
        changes["quality_grade_id"] = _grade_id(data, changes.pop("quality_grade"))
    if changes.get("harvested_at", 0) > harvest.created_at:
        raise InvalidValueError(
            "harvested_at cannot be after the harvest was logged (created_at)."
        )
    return to_response(data.update_harvest(harvest, changes))


def delete_harvest(data: HarvestData, harvest_id: int) -> None:
    data.delete_harvest(_existing_harvest(data, harvest_id))
