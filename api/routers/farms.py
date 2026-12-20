from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.farms import FarmRepository, get_farm_repository
from api.routers.access import CurrentUserDep
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.farms import FarmCreate, FarmFilters, FarmRead, FarmUpdate
from api.schemas.pagination import Page
from api.services.farms import FarmService

router = APIRouter(prefix="/farms", tags=["farms"])


def get_farm_service(
    repository: Annotated[FarmRepository, Depends(get_farm_repository)],
    user: CurrentUserDep,
) -> FarmService:
    return FarmService(repository, user=user)


ServiceDep = Annotated[FarmService, Depends(get_farm_service)]


@router.get(
    "",
    response_model=Page[FarmRead],
    summary="List farms",
    responses=error_responses(422),
)
def list_farms(filters: Annotated[FarmFilters, Query()], service: ServiceDep):
    """List farms.
    Filter by city, infrastructure type, growing system or name."""
    return service.list_farms(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=FarmRead,
    summary="Create a farm",
    responses=error_responses(409, 422),
)
def create_farm(
    data: FarmCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Create a farm. The `Location` header points to the new farm."""
    farm = service.create_farm(data)
    response.headers["Location"] = str(request.url_for("get_farm", farm_id=farm.id))
    return farm


@router.get(
    "/{farm_id}",
    response_model=FarmRead,
    summary="Get a farm",
    responses=error_responses(404, 422),
)
def get_farm(farm_id: ResourceId, service: ServiceDep):
    return service.get_farm(farm_id)


@router.patch(
    "/{farm_id}",
    response_model=FarmRead,
    summary="Update a farm",
    responses=error_responses(404, 409, 422),
)
def update_farm(farm_id: ResourceId, data: FarmUpdate, service: ServiceDep):
    """Change only the fields that are sent."""
    return service.update_farm(farm_id, data)


@router.delete(
    "/{farm_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a farm",
    responses=error_responses(404, 422),
)
def delete_farm(farm_id: ResourceId, service: ServiceDep):
    """Mark the farm and all of its sensors as deleted."""
    service.delete_farm(farm_id)
