from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.sensor import SensorRepository, get_sensor_repository
from api.schemas.pagination import Page, PageParams
from api.schemas.problem import CONFLICT, INVALID, NOT_FOUND
from api.schemas.sensor import SensorCreate, SensorResponse, SensorUpdate
from api.services import sensor as service

router = APIRouter(prefix="/sensors", tags=["sensors"])

Repository = Annotated[SensorRepository, Depends(get_sensor_repository)]
Pagination = Annotated[PageParams, Query()]
FarmFilter = Annotated[
    int | None, Query(gt=0, description="Only sensors on this farm.")
]
TypeFilter = Annotated[str | None, Query(description="Only sensors of this type.")]


@router.get("", responses=INVALID)
def list_sensors(
    repository: Repository,
    page: Pagination,
    farm_id: FarmFilter = None,
    sensor_type: TypeFilter = None,
) -> Page[SensorResponse]:
    return service.list_sensors(repository, page, farm_id, sensor_type)


@router.get("/{sensor_id}", responses=NOT_FOUND)
def get_sensor(sensor_id: int, repository: Repository) -> SensorResponse:
    return service.get_sensor(repository, sensor_id)


@router.post("", status_code=status.HTTP_201_CREATED, responses={**CONFLICT, **INVALID})
def create_sensor(body: SensorCreate, repository: Repository) -> SensorResponse:
    return service.create_sensor(repository, body)


@router.patch("/{sensor_id}", responses={**NOT_FOUND, **CONFLICT, **INVALID})
def update_sensor(
    sensor_id: int, body: SensorUpdate, repository: Repository
) -> SensorResponse:
    """Change the type or serial number. The farm cannot be changed."""
    return service.update_sensor(repository, sensor_id, body)


@router.delete(
    "/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
def delete_sensor(sensor_id: int, repository: Repository) -> None:
    """Soft delete: the row stays, but it is no longer returned."""
    service.delete_sensor(repository, sensor_id)
