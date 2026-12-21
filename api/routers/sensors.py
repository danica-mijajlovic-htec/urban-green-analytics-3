from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.sensors import SensorRepository, get_sensor_repository
from api.routers.authorization import ScopeDep, requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorRead,
    SensorUpdate,
)
from api.services.authorization import Action, Resource
from api.services.sensors import SensorService

router = APIRouter(prefix="/sensors", tags=["sensors"])


def get_sensor_service(
    scope: ScopeDep,
    repository: Annotated[SensorRepository, Depends(get_sensor_repository)],
) -> SensorService:
    return SensorService(repository, farm_scope=scope)


ServiceDep = Annotated[SensorService, Depends(get_sensor_service)]


@router.get(
    "",
    response_model=Page[SensorRead],
    summary="List sensors",
    responses=error_responses(422),
)
@requires(Resource.SENSORS, Action.READ)
def list_sensors(filters: Annotated[SensorFilters, Query()], service: ServiceDep):
    """List sensors, optionally of one farm or one sensor type."""
    return service.list_sensors(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SensorRead,
    summary="Create a sensor",
    responses=error_responses(409, 422),
)
@requires(Resource.SENSORS, Action.WRITE)
def create_sensor(
    data: SensorCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Install a sensor in a farm.
    The farm cannot be changed afterwards."""
    sensor = service.create_sensor(data)
    response.headers["Location"] = str(
        request.url_for("get_sensor", sensor_id=sensor.id)
    )
    return sensor


@router.get(
    "/{sensor_id}",
    response_model=SensorRead,
    summary="Get a sensor",
    responses=error_responses(404, 422),
)
@requires(Resource.SENSORS, Action.READ)
def get_sensor(sensor_id: ResourceId, service: ServiceDep):
    return service.get_sensor(sensor_id)


@router.patch(
    "/{sensor_id}",
    response_model=SensorRead,
    summary="Update a sensor",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.SENSORS, Action.WRITE)
def update_sensor(sensor_id: ResourceId, data: SensorUpdate, service: ServiceDep):
    """Change only the fields sent.
    `farm_id` is not accepted."""
    return service.update_sensor(sensor_id, data)


@router.delete(
    "/{sensor_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a sensor",
    responses=error_responses(404, 422),
)
@requires(Resource.SENSORS, Action.WRITE)
def delete_sensor(sensor_id: ResourceId, service: ServiceDep):
    """Mark the sensor as deleted. Its serial number stays reserved."""
    service.delete_sensor(sensor_id)
