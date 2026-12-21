from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from api.data_access.users import UserRepository, get_user_repository
from api.routers.authorization import requires
from api.routers.params import ResourceId
from api.schemas.errors import error_responses
from api.schemas.pagination import Page, PaginationParams
from api.schemas.users import Assignments, UserCreate, UserRead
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
def list_users(params: Annotated[PaginationParams, Query()], service: ServiceDep):
    """List the active users with their role and farms."""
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
):
    """Create a user. The `Location` header points to the new user.

    If the email belongs to a deactivated user, that account
    is restored with the new details instead of creating
    a second one."""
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


@router.put(
    "/{user_id}/assignments",
    response_model=UserRead,
    summary="Change a user's role and farms",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def change_assignments(user_id: ResourceId, data: Assignments, service: ServiceDep):
    """Replace the role and the farms together.
    Refused with 409 if no active admin would remain."""
    return service.change_assignments(user_id, data)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
    responses=error_responses(404, 409, 422),
)
@requires(Resource.USERS, Action.WRITE)
def deactivate_user(user_id: ResourceId, service: ServiceDep):
    """Mark the user and their farm assignments as deleted.
    Refused with 409 if no active admin would remain."""
    service.deactivate_user(user_id)
