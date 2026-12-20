from typing import Annotated

from fastapi import Depends, Query, Request, Response, status

from api.authorization import Resource
from api.data_access.sensors import SensorRepository, get_sensor_repository
from api.routers.authz import AccessDep, authorized_router
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorRead,
    SensorUpdate,
)
from api.services.sensors import SensorService

router = authorized_router(Resource.SENSOR, prefix="/sensors", tags=["sensors"])


def get_sensor_service(
    repository: Annotated[SensorRepository, Depends(get_sensor_repository)],
) -> SensorService:
    return SensorService(repository)


ServiceDep = Annotated[SensorService, Depends(get_sensor_service)]


@router.get(
    "",
    response_model=Page[SensorRead],
    summary="List sensors",
    responses=error_responses(403, 422),
)
def list_sensors(
    filters: Annotated[SensorFilters, Query()],
    service: ServiceDep,
    access: AccessDep,
):
    """List the sensors you may see, optionally of one farm or type."""
    return service.list_sensors(access, filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SensorRead,
    summary="Create a sensor",
    responses=error_responses(403, 409, 422),
)
def create_sensor(
    data: SensorCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
    access: AccessDep,
):
    """Install a sensor in a farm.
    The farm cannot be changed afterwards."""
    sensor = service.create_sensor(access, data)
    response.headers["Location"] = str(
        request.url_for("get_sensor", sensor_id=sensor.id)
    )
    return sensor


@router.get(
    "/{sensor_id}",
    response_model=SensorRead,
    summary="Get a sensor",
    responses=error_responses(403, 404, 422),
)
def get_sensor(sensor_id: ResourceId, service: ServiceDep, access: AccessDep):
    return service.get_sensor(access, sensor_id)


@router.patch(
    "/{sensor_id}",
    response_model=SensorRead,
    summary="Update a sensor",
    responses=error_responses(403, 404, 409, 422),
)
def update_sensor(
    sensor_id: ResourceId,
    data: SensorUpdate,
    service: ServiceDep,
    access: AccessDep,
):
    """Change only the fields sent.
    `farm_id` is not accepted."""
    return service.update_sensor(access, sensor_id, data)


@router.delete(
    "/{sensor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a sensor",
    responses=error_responses(403, 404, 422),
)
def delete_sensor(sensor_id: ResourceId, service: ServiceDep, access: AccessDep):
    """Mark the sensor as deleted. Its serial number stays reserved."""
    service.delete_sensor(access, sensor_id)
