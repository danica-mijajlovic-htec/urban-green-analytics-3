from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.harvests import HarvestRepository, get_harvest_repository
from api.routers.authorization import ScopeDep, requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestRead,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.services.authorization import Action, Resource
from api.services.harvests import HarvestService

router = APIRouter(prefix="/harvests", tags=["harvests"])


def get_harvest_service(
    scope: ScopeDep,
    repository: Annotated[
        HarvestRepository,
        Depends(get_harvest_repository),
    ],
) -> HarvestService:
    return HarvestService(repository, farm_scope=scope)


ServiceDep = Annotated[HarvestService, Depends(get_harvest_service)]


@router.get(
    "",
    response_model=Page[HarvestRead],
    summary="List harvests",
    responses=error_responses(422),
)
@requires(Resource.HARVESTS, Action.READ)
def list_harvests(filters: Annotated[HarvestFilters, Query()], service: ServiceDep):
    """List harvests, newest harvest first by default.

    Filter by farm, crop, quality grade and a harvest time range
    (`harvested_from`, `harvested_to`, UTC epoch seconds, inclusive).
    The range is on `harvested_at`, when the crop was harvested, not
    on `created_at`, when the harvest was logged.
    """
    return service.list_harvests(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=HarvestRead,
    summary="Log a harvest",
    responses=error_responses(404, 422),
)
@requires(Resource.HARVESTS, Action.WRITE)
def create_harvest(
    data: HarvestCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Log a harvest. The `Location` header points to the new harvest.

    `harvested_at` can't be in the future. `created_at` and
    `updated_at` are set by the API.
    """
    harvest = service.create_harvest(data)
    response.headers["Location"] = str(
        request.url_for("get_harvest", harvest_id=harvest.id)
    )
    return harvest


@router.get(
    "/{harvest_id}",
    response_model=HarvestRead,
    summary="Get a harvest",
    responses=error_responses(404, 422),
)
@requires(Resource.HARVESTS, Action.READ)
def get_harvest(harvest_id: ResourceId, service: ServiceDep):
    return service.get_harvest(harvest_id)


@router.patch(
    "/{harvest_id}",
    response_model=HarvestRead,
    summary="Update a harvest",
    responses=error_responses(404, 422),
)
@requires(Resource.HARVESTS, Action.WRITE)
def update_harvest(harvest_id: ResourceId, data: HarvestUpdate, service: ServiceDep):
    """Change only the fields that are sent.

    `harvested_at` can't be later than `created_at`, which never
    changes.
    """
    return service.update_harvest(harvest_id, data)


@router.delete(
    "/{harvest_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a harvest",
    responses=error_responses(404, 422),
)
@requires(Resource.HARVESTS, Action.WRITE)
def delete_harvest(harvest_id: ResourceId, service: ServiceDep):
    """Mark the harvest as deleted. It no longer appears anywhere."""
    service.delete_harvest(harvest_id)
