from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.authorization import Resource
from api.data_access.reference import ReferenceRepository, get_reference_repository
from api.routers.authz import authorized_router
from api.schemas.errors import error_responses
from api.schemas.pagination import Page, PaginationParams
from api.schemas.reference import CityRead, NamedReference, SensorTypeRead
from api.services.reference import ReferenceService


def get_reference_service(
    repository: Annotated[ReferenceRepository, Depends(get_reference_repository)],
) -> ReferenceService:
    return ReferenceService(repository)


ServiceDep = Annotated[ReferenceService, Depends(get_reference_service)]

# Sensor types are part of the sensor domain, so they have their own
# resource in the matrix. Everything else is plain reference data.
_values = authorized_router(Resource.REFERENCE, tags=["reference values"])
_sensor_types = authorized_router(Resource.SENSOR_TYPE, tags=["reference values"])

LISTS = [
    (
        _sensor_types,
        "/sensor-types",
        "sensor-types",
        SensorTypeRead,
        "List sensor types",
    ),
    (
        _values,
        "/crop-categories",
        "crop-categories",
        NamedReference,
        "List crop categories",
    ),
    (
        _values,
        "/infrastructure-types",
        "infrastructure-types",
        NamedReference,
        "List infrastructure types",
    ),
    (
        _values,
        "/growing-system-types",
        "growing-system-types",
        NamedReference,
        "List growing system types",
    ),
    (_values, "/cities", "cities", CityRead, "List cities"),
    (
        _values,
        "/quality-grades",
        "quality-grades",
        NamedReference,
        "List quality grades",
    ),
]


def add_list_route(
    target: APIRouter, path: str, kind: str, schema: type, summary: str
) -> None:
    def endpoint(params: Annotated[PaginationParams, Query()], service: ServiceDep):
        return service.list_values(kind, schema, params)

    target.add_api_route(
        path,
        endpoint,
        methods=["GET"],
        name=f"list_{kind.replace('-', '_')}",
        response_model=Page[schema],
        summary=summary,
        description="Read-only values a client needs to fill in a form.",
        responses=error_responses(403, 422),
    )


for route in LISTS:
    add_list_route(*route)

# One router for main.py. include_router keeps each route's class, so
# every route stays tied to its own resource.
router = APIRouter()
router.include_router(_values)
router.include_router(_sensor_types)
