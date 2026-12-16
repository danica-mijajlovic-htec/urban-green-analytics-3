from collections.abc import Callable
from typing import Protocol

from pydantic import BaseModel

from api.data_access.models.reference import (
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    SensorType,
)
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

    def list_cities(self, limit: int, offset: int) -> tuple[list[City], int]: ...

    def list_infrastructure_types(
        self, limit: int, offset: int
    ) -> tuple[list[InfrastructureType], int]: ...

    def list_growing_system_types(
        self, limit: int, offset: int
    ) -> tuple[list[GrowingSystemType], int]: ...

    def list_sensor_types(
        self, limit: int, offset: int
    ) -> tuple[list[SensorType], int]: ...

    def list_crop_categories(
        self, limit: int, offset: int
    ) -> tuple[list[CropCategory], int]: ...


def _paginate[R, T: BaseModel](
    fetch: Callable[[int, int], tuple[list[R], int]],
    schema: type[T],
    response_type: type[PaginatedResponse[T]],
    pagination: PaginationParams,
) -> PaginatedResponse[T]:
    """Convert database rows into a paginated API response."""
    rows, total = fetch(pagination.limit, pagination.offset)

    items = [schema.model_validate(row) for row in rows]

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
        CityResponse,
        PaginatedResponse[CityResponse],
        pagination,
    )


def list_infrastructure_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[InfrastructureTypeResponse]:
    return _paginate(
        store.list_infrastructure_types,
        InfrastructureTypeResponse,
        PaginatedResponse[InfrastructureTypeResponse],
        pagination,
    )


def list_growing_system_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[GrowingSystemTypeResponse]:
    return _paginate(
        store.list_growing_system_types,
        GrowingSystemTypeResponse,
        PaginatedResponse[GrowingSystemTypeResponse],
        pagination,
    )


def list_sensor_types(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[SensorTypeResponse]:
    return _paginate(
        store.list_sensor_types,
        SensorTypeResponse,
        PaginatedResponse[SensorTypeResponse],
        pagination,
    )


def list_crop_categories(
    store: ReferenceStore,
    pagination: PaginationParams,
) -> PaginatedResponse[CropCategoryResponse]:
    return _paginate(
        store.list_crop_categories,
        CropCategoryResponse,
        PaginatedResponse[CropCategoryResponse],
        pagination,
    )
