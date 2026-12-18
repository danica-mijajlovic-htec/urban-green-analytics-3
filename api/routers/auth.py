from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from api.authorization import Principal
from api.config import get_settings
from api.data_access.users import UserRepository, get_user_repository
from api.schemas.auth import Token
from api.schemas.errors import error_responses
from api.services.auth import AuthService

LOGIN_PATH = "/v1/auth/login"

router = APIRouter(prefix="/auth", tags=["auth"])

# auto_error=False: a missing token also reaches current_user(), so it
# gets the same 401 body as every other bad token.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=LOGIN_PATH, auto_error=False)


def get_auth_service(
    repository: Annotated[UserRepository, Depends(get_user_repository)],
) -> AuthService:
    settings = get_settings()
    return AuthService(
        repository,
        secret=settings.jwt_secret.get_secret_value(),
        token_minutes=settings.access_token_minutes,
    )


ServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)], service: ServiceDep
) -> Principal:
    user = service.current_user(token)
    return service.principal_of(user)


@router.post(
    "/login",
    response_model=Token,
    summary="Log in",
    responses=error_responses(401, 422),
)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], service: ServiceDep):
    """Check an email and password and return a signed token.

    The form sends the email as `username`, as OAuth2 requires.
    """
    return service.login(form.username, form.password)
