from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.crops import CropRepository, get_crop_repository
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.crops import CropCreate, CropFilters, CropRead, CropUpdate
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.services.authorization import Action, Resource
from api.services.crops import CropService

router = APIRouter(prefix="/crops", tags=["crops"])


def get_crop_service(
    repository: Annotated[CropRepository, Depends(get_crop_repository)],
) -> CropService:
    return CropService(repository)


ServiceDep = Annotated[CropService, Depends(get_crop_service)]


@router.get(
    "",
    response_model=Page[CropRead],
    summary="List crops",
    responses=error_responses(422),
)
@requires(Resource.CROPS, Action.READ)
def list_crops(filters: Annotated[CropFilters, Query()], service: ServiceDep):
    """List crops, newest id last, one page at a time."""
    return service.list_crops(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CropRead,
    summary="Create a crop",
    responses=error_responses(409, 422),
)
@requires(Resource.CROPS, Action.WRITE)
def create_crop(
    data: CropCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Create a crop. The `Location` header points to the new crop."""
    crop = service.create_crop(data)
    response.headers["Location"] = str(request.url_for("get_crop", crop_id=crop.id))
    return crop


@router.get(
    "/{crop_id}",
    response_model=CropRead,
    summary="Get a crop",
    responses=error_responses(404, 422),
)
@requires(Resource.CROPS, Action.READ)
def get_crop(crop_id: ResourceId, service: ServiceDep):
    return service.get_crop(crop_id)


@router.patch(
    "/{crop_id}",
    response_model=CropRead,
    summary="Update a crop",
    responses=error_responses(404, 422),
)
@requires(Resource.CROPS, Action.WRITE)
def update_crop(crop_id: ResourceId, data: CropUpdate, service: ServiceDep):
    """Change only the fields that are sent."""
    return service.update_crop(crop_id, data)


@router.delete(
    "/{crop_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a crop",
    responses=error_responses(404, 422),
)
@requires(Resource.CROPS, Action.WRITE)
def delete_crop(crop_id: ResourceId, service: ServiceDep):
    """Mark the crop as deleted."""
    service.delete_crop(crop_id)
