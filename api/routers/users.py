from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.users import UserRepository, get_user_repository
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.schemas.users import (
    UserCreate,
    UserFilters,
    UserReactivate,
    UserRead,
    UserUpdate,
)
from api.services.authorization import Action, Resource
from api.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(
    repository: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserService:
    return UserService(repository)


ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get(
    "",
    response_model=Page[UserRead],
    summary="List users",
    responses=error_responses(422),
)
@requires(Resource.USERS, Action.READ)
def list_users(filters: Annotated[UserFilters, Query()], service: ServiceDep):
    """Active users, or deactivated ones with `deactivated=true`."""
    return service.list_users(filters)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserRead,
    summary="Create a user",
    responses=error_responses(409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def create_user(
    data: UserCreate,
    request: Request,
    response: Response,
    service: ServiceDep,
):
    """Create a user. The `Location` header points to the new user."""
    user = service.create_user(data)
    response.headers["Location"] = str(request.url_for("get_user", user_id=user.id))
    return user


@router.get(
    "/{user_id}",
    response_model=UserRead,
    summary="Get a user",
    responses=error_responses(404, 422),
)
@requires(Resource.USERS, Action.READ)
def get_user(user_id: ResourceId, service: ServiceDep):
    return service.get_user(user_id)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    summary="Update a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def update_user(user_id: ResourceId, data: UserUpdate, service: ServiceDep):
    """Change only the sent fields. Assignments replace the list."""
    return service.update_user(user_id, data)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def deactivate_user(user_id: ResourceId, service: ServiceDep):
    """Deactivate the user. 409 if they are the last active admin."""
    service.deactivate_user(user_id)


@router.post(
    "/{user_id}/reactivate",
    response_model=UserRead,
    summary="Reactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def reactivate_user(user_id: ResourceId, data: UserReactivate, service: ServiceDep):
    """Bring back a deactivated user with a new password and roles."""
    return service.reactivate_user(user_id, data)
