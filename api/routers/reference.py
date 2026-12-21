from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.data_access.reference import ReferenceRepository, get_reference_repository
from api.routers.authorization import requires
from api.schemas.errors import error_responses
from api.schemas.pagination import Page, PaginationParams
from api.schemas.reference import CityRead, NamedReference, SensorTypeRead
from api.services.authorization import Action, Resource
from api.services.reference import ReferenceService

router = APIRouter(tags=["reference values"])


def get_reference_service(
    repository: Annotated[ReferenceRepository, Depends(get_reference_repository)],
) -> ReferenceService:
    return ReferenceService(repository)


ServiceDep = Annotated[ReferenceService, Depends(get_reference_service)]

LISTS = [
    (
        "/sensor-types",
        "sensor-types",
        SensorTypeRead,
        "List sensor types",
        Resource.SENSOR_TYPES,
    ),
    (
        "/crop-categories",
        "crop-categories",
        NamedReference,
        "List crop categories",
        Resource.REFERENCE,
    ),
    (
        "/infrastructure-types",
        "infrastructure-types",
        NamedReference,
        "List infrastructure types",
        Resource.REFERENCE,
    ),
    (
        "/growing-system-types",
        "growing-system-types",
        NamedReference,
        "List growing system types",
        Resource.REFERENCE,
    ),
    (
        "/cities",
        "cities",
        CityRead,
        "List cities",
        Resource.REFERENCE,
    ),
    (
        "/quality-grades",
        "quality-grades",
        NamedReference,
        "List quality grades",
        Resource.REFERENCE,
    ),
]


def add_list_route(
    path: str,
    kind: str,
    schema: type,
    summary: str,
    resource: Resource,
) -> None:
    @requires(resource, Action.READ)
    def endpoint(
        params: Annotated[PaginationParams, Query()],
        service: ServiceDep,
    ):
        return service.list_values(kind, schema, params)

    router.add_api_route(
        path,
        endpoint,
        methods=["GET"],
        name=f"list_{kind.replace('-', '_')}",
        response_model=Page[schema],
        summary=summary,
        description="Read-only values a client needs to fill in a form.",
        responses=error_responses(422),
    )


for route in LISTS:
    add_list_route(*route)
