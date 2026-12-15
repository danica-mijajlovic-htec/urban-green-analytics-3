from collections.abc import Callable
from typing import Protocol

from pydantic import BaseModel

from api.schemas.common import PaginatedResponse, PaginationParams
from api.schemas.reference import (
    CityResponse,
    CropCategoryResponse,
    GrowingSystemTypeResponse,
    InfrastructureTypeResponse,
    SensorTypeResponse,
)


class ReferenceStore(Protocol):
    """Define the data access contract for reference values."""

    def list_cities(
        self, limit: int, offset: int
    ) -> tuple[list[CityResponse], int]: ...

    def list_infrastructure_types(
        self, limit: int, offset: int
    ) -> tuple[list[InfrastructureTypeResponse], int]: ...

    def list_growing_system_types(
        self, limit: int, offset: int
    ) -> tuple[list[GrowingSystemTypeResponse], int]: ...

    def list_sensor_types(
        self, limit: int, offset: int
    ) -> tuple[list[SensorTypeResponse], int]: ...

    def list_crop_categories(
        self, limit: int, offset: int
    ) -> tuple[list[CropCategoryResponse], int]: ...


def _paginate[T: BaseModel](
    fetch: Callable[[int, int], tuple[list[T], int]],
    response_type: type[PaginatedResponse[T]],
    pagination: PaginationParams,
) -> PaginatedResponse[T]:
    """Build a paginated reference response."""
    items, total = fetch(pagination.limit, pagination.offset)

    return response_type(
        items=items,
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


def list_cities(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[CityResponse]:
    return _paginate(
        store.list_cities,
        PaginatedResponse[CityResponse],
        pagination,
    )


def list_infrastructure_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[InfrastructureTypeResponse]:
    return _paginate(
        store.list_infrastructure_types,
        PaginatedResponse[InfrastructureTypeResponse],
        pagination,
    )


def list_growing_system_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[GrowingSystemTypeResponse]:
    return _paginate(
        store.list_growing_system_types,
        PaginatedResponse[GrowingSystemTypeResponse],
        pagination,
    )


def list_sensor_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[SensorTypeResponse]:
    return _paginate(
        store.list_sensor_types,
        PaginatedResponse[SensorTypeResponse],
        pagination,
    )


def list_crop_categories(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[CropCategoryResponse]:
    return _paginate(
        store.list_crop_categories,
        PaginatedResponse[CropCategoryResponse],
        pagination,
    )
