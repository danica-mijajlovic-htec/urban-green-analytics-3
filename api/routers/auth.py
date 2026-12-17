from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from api.config import Settings, get_settings
from api.data_access.users import UserRepository, get_user_repository
from api.schemas.auth import Token
from api.schemas.errors import error_responses
from api.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


def get_auth_service(
    repository: Annotated[UserRepository, Depends(get_user_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(
        repository,
        secret=settings.jwt_secret.get_secret_value(),
        expire_minutes=settings.jwt_expire_minutes,
    )


@router.post(
    "/login",
    response_model=Token,
    summary="Log in",
    responses=error_responses(401, 422),
)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    """Log in with email and password, returning a signed token.
    Email is passed as username for Swagger UI.
    Invalid credentials return the same error
    """
    return service.login(form.username, form.password)
