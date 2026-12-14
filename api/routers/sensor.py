from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from api.data_access.sensor import SensorRepository, get_sensor_repository
from api.schemas.pagination import Page, PageParams
from api.schemas.sensor import SensorCreate, SensorResponse, SensorUpdate
from api.services import sensor as service

router = APIRouter(prefix="/sensors", tags=["sensors"])

Repository = Annotated[SensorRepository, Depends(get_sensor_repository)]
Pagination = Annotated[PageParams, Query()]
FarmFilter = Annotated[
    int | None, Query(gt=0, description="Only sensors on this farm.")
]
TypeFilter = Annotated[str | None, Query(description="Only sensors of this type.")]


@router.get("")
def list_sensors(
    repository: Repository,
    page: Pagination,
    farm_id: FarmFilter = None,
    sensor_type: TypeFilter = None,
) -> Page[SensorResponse]:
    return service.list_sensors(repository, page, farm_id, sensor_type)


@router.get("/{sensor_id}")
def get_sensor(sensor_id: int, repository: Repository) -> SensorResponse:
    return service.get_sensor(repository, sensor_id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_sensor(body: SensorCreate, repository: Repository) -> SensorResponse:
    return service.create_sensor(repository, body)


@router.patch("/{sensor_id}")
def update_sensor(
    sensor_id: int, body: SensorUpdate, repository: Repository
) -> SensorResponse:
    return service.update_sensor(repository, sensor_id, body)


@router.delete("/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensor(sensor_id: int, repository: Repository) -> None:
    service.delete_sensor(repository, sensor_id)
