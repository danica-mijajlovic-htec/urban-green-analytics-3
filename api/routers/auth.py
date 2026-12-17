from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from api.config import get_settings
from api.data_access.users import UserRepository, get_user_repository
from api.schemas.auth import Token
from api.schemas.errors import error_responses
from api.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(
    store: Annotated[UserRepository, Depends(get_user_repository)],
) -> AuthService:
    settings = get_settings()
    return AuthService(store, settings.jwt_secret, settings.jwt_expire_minutes)


@router.post("/login", responses=error_responses(401, 422))
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> Token:
    """Log in with email and password and get an access token.

    Send a form, not JSON, as OAuth2 expects: the email goes in
    `username`. A wrong email and a wrong password get the same 401.
    """
    return service.login(form.username, form.password)
