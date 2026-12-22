from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.users import UserRepository, get_user_repository
from api.models import User
from api.routers.auth import get_current_user
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page, PaginationParams
from api.schemas.users import UserCreate, UserRead, UserUpdate
from api.services.authorization import Action, Resource
from api.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(
    repository: Annotated[
        UserRepository,
        Depends(get_user_repository),
    ],
) -> UserService:
    return UserService(repository)


ServiceDep = Annotated[UserService, Depends(get_user_service)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]


@router.get(
    "",
    response_model=Page[UserRead],
    summary="List users",
    responses=error_responses(422),
)
@requires(Resource.USERS, Action.READ)
def list_users(
    params: Annotated[PaginationParams, Query()],
    service: ServiceDep,
):
    """List active users with their role and farm assignments."""
    return service.list_users(params)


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
    current_user: CurrentUserDep,
):
    """Create a user with valid role and farm assignments."""
    user = service.create_user(
        data,
        actor_id=current_user.id,
    )

    response.headers["Location"] = str(request.url_for("get_user", user_id=user.id))

    return user


@router.post(
    "/reactivate",
    status_code=status.HTTP_200_OK,
    response_model=UserRead,
    summary="Reactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def reactivate_user(
    data: UserCreate,
    service: ServiceDep,
    current_user: CurrentUserDep,
):
    """Reactivate a deleted user with a password and new assignments."""
    return service.reactivate_user(
        data,
        actor_id=current_user.id,
    )


@router.get(
    "/{user_id}",
    response_model=UserRead,
    summary="Get a user",
    responses=error_responses(404, 422),
)
@requires(Resource.USERS, Action.READ)
def get_user(
    user_id: ResourceId,
    service: ServiceDep,
):
    """Get an active user and their assignments."""
    return service.get_user(user_id)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    summary="Update user assignments",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def update_user(
    user_id: ResourceId,
    data: UserUpdate,
    service: ServiceDep,
    current_user: CurrentUserDep,
):
    """Replace the user's active role and farm assignments."""
    return service.update_user(
        user_id,
        data,
        actor_id=current_user.id,
    )


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def deactivate_user(
    user_id: ResourceId,
    service: ServiceDep,
    current_user: CurrentUserDep,
):
    """Deactivate a user and all their active assignments."""
    service.deactivate_user(
        user_id,
        actor_id=current_user.id,
    )
