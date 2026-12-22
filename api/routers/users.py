from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.users import UserRepository, get_user_repository
from api.routers.auth import get_current_user
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.schemas.users import (
    GrantsUpdate,
    UserCreate,
    UserFilters,
    UserReactivate,
    UserRead,
)
from api.services.authorization import Action, Resource
from api.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(
    user: Annotated[Any, Depends(get_current_user)],
    repository: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserService:
    return UserService(repository, current_user_id=user.id)


ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get(
    "",
    response_model=Page[UserRead],
    summary="List users",
    responses=error_responses(422),
)
@requires(Resource.USERS, Action.READ)
def list_users(filters: Annotated[UserFilters, Query()], service: ServiceDep):
    """List active users, or deactivated
    ones with `deactivated=true`."""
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
    """Get a user, active or deactivated."""
    return service.get_user(user_id)


@router.put(
    "/{user_id}/grants",
    response_model=UserRead,
    summary="Change a user's roles and farms",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def replace_grants(user_id: ResourceId, data: GrantsUpdate, service: ServiceDep):
    """Replace all of the user's roles and farms.

    Takes effect on the user's next request.
    """
    return service.replace_grants(user_id, data)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def deactivate_user(user_id: ResourceId, service: ServiceDep):
    """Deactivate the account and remove its roles.

    The user can't log in, and tokens they already hold stop working.
    """
    service.deactivate_user(user_id)


@router.post(
    "/{user_id}/reactivate",
    response_model=UserRead,
    summary="Reactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def reactivate_user(user_id: ResourceId, data: UserReactivate, service: ServiceDep):
    """Give a deactivated account back, with a new password and roles.

    The old password stops working.
    """
    return service.reactivate_user(user_id, data)
