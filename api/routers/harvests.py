from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.harvests import HarvestRepository, get_harvest_repository
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.harvests import (
    HarvestCreate,
    HarvestFilters,
    HarvestRead,
    HarvestUpdate,
)
from api.schemas.pagination import Page
from api.services.harvests import HarvestService

router = APIRouter(prefix="/harvests", tags=["harvests"])


def get_harvest_service(
    repository: Annotated[HarvestRepository, Depends(get_harvest_repository)],
) -> HarvestService:
    return HarvestService(repository)


ServiceDep = Annotated[HarvestService, Depends(get_harvest_service)]


@router.get(
    "",
    response_model=Page[HarvestRead],
    summary="List harvests",
    responses=error_responses(422),
)
def list_harvests(filters: Annotated[HarvestFilters, Query()], service: ServiceDep):
    """List harvests, newest harvest first by default.

    Filter by farm, crop, quality grade and a harvest time range
    (`harvested_from` and `harvested_to`, both inclusive). All times are
    UTC epoch seconds. `harvested_at` is when the crop was harvested;
    `created_at` is when the entry was logged, and can be days later."""
    return service.list_harvests(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=HarvestRead,
    summary="Log a harvest",
    responses=error_responses(422),
)
def create_harvest(
    data: HarvestCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Log a harvest.
    `created_at` is set by the API,
    `harvested_at` is sent by the client and cannot be in the future."""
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
def get_harvest(harvest_id: ResourceId, service: ServiceDep):
    return service.get_harvest(harvest_id)


@router.patch(
    "/{harvest_id}",
    response_model=HarvestRead,
    summary="Update a harvest",
    responses=error_responses(404, 422),
)
def update_harvest(harvest_id: ResourceId, data: HarvestUpdate, service: ServiceDep):
    """Change only the fields sent.
    `farm_id`, `crop_id` and `created_at` are not accepted."""
    return service.update_harvest(harvest_id, data)


@router.delete(
    "/{harvest_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a harvest",
    responses=error_responses(404, 422),
)
def delete_harvest(harvest_id: ResourceId, service: ServiceDep):
    """Mark the harvest as deleted."""
    service.delete_harvest(harvest_id)
