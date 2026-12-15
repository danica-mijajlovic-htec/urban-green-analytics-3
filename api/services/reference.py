from collections.abc import Sequence
from typing import Any, Protocol

from pydantic import BaseModel

from api.schemas.pagination import Page, PageParams
from api.schemas.reference import (
    CityResponse,
    LookupResponse,
    SensorTypeResponse,
)

type Rows = tuple[Sequence[Any], int]


class ReferenceData(Protocol):
    def list_sensor_types(self, limit: int, offset: int) -> Rows: ...
    def list_crop_categories(self, limit: int, offset: int) -> Rows: ...
    def list_infrastructure_types(self, limit: int, offset: int) -> Rows: ...
    def list_growing_system_types(self, limit: int, offset: int) -> Rows: ...
    def list_cities(self, limit: int, offset: int) -> Rows: ...
    def list_quality_grades(self, limit: int, offset: int) -> Rows: ...


def to_page[T: BaseModel](schema: type[T], rows: Rows, params: PageParams) -> Page[T]:
    items, total = rows
    return Page(
        items=[schema.model_validate(item) for item in items],
        total=total,
        limit=params.limit,
        offset=params.offset,
    )


def list_sensor_types(
    data: ReferenceData, params: PageParams
) -> Page[SensorTypeResponse]:
    rows = data.list_sensor_types(params.limit, params.offset)
    return to_page(SensorTypeResponse, rows, params)


def list_crop_categories(
    data: ReferenceData, params: PageParams
) -> Page[LookupResponse]:
    rows = data.list_crop_categories(params.limit, params.offset)
    return to_page(LookupResponse, rows, params)


def list_infrastructure_types(
    data: ReferenceData, params: PageParams
) -> Page[LookupResponse]:
    rows = data.list_infrastructure_types(params.limit, params.offset)
    return to_page(LookupResponse, rows, params)


def list_growing_system_types(
    data: ReferenceData, params: PageParams
) -> Page[LookupResponse]:
    rows = data.list_growing_system_types(params.limit, params.offset)
    return to_page(LookupResponse, rows, params)


def list_cities(data: ReferenceData, params: PageParams) -> Page[CityResponse]:
    rows = data.list_cities(params.limit, params.offset)
    return to_page(CityResponse, rows, params)


def list_quality_grades(
    data: ReferenceData, params: PageParams
) -> Page[LookupResponse]:
    rows = data.list_quality_grades(params.limit, params.offset)
    return to_page(LookupResponse, rows, params)
