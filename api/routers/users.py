from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.users import UserRepository, get_user_repository
from api.routers.auth import get_current_user
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page
from api.schemas.users import (
    UserCreate,
    UserFilters,
    UserRead,
    UserRestore,
    UserUpdate,
)
from api.services.authorization import Action, Resource
from api.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(
    user: Annotated[Any, Depends(get_current_user)],
    repository: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserService:
    return UserService(repository, actor_id=user.id)


ServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get(
    "",
    response_model=Page[UserRead],
    summary="List users",
    responses=error_responses(422),
)
@requires(Resource.USERS, Action.READ)
def list_users(filters: Annotated[UserFilters, Query()], service: ServiceDep):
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
    data: UserCreate, request: Request, response: Response, service: ServiceDep
):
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
    summary="Change role or farms",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def update_user(user_id: ResourceId, data: UserUpdate, service: ServiceDep):
    return service.update_user(user_id, data)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def deactivate_user(user_id: ResourceId, service: ServiceDep):
    service.deactivate_user(user_id)


@router.post(
    "/{user_id}/restore",
    response_model=UserRead,
    summary="Restore a deactivated user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def restore_user(user_id: ResourceId, data: UserRestore, service: ServiceDep):
    return service.restore_user(user_id, data)
