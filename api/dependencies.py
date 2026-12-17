from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from api.config import Settings, get_settings
from api.data_access.auth import UserAuthRepository, get_user_auth_repository
from api.services.auth import AuthService, authenticate

# auto_error is off, so a missing token gets our own error format.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/v1/auth/login",
    auto_error=False,
    description="Log in with your email as the username.",
)

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_auth_service(
    repository: Annotated[UserAuthRepository, Depends(get_user_auth_repository)],
    settings: SettingsDep,
) -> AuthService:
    return AuthService(
        repository,
        secret=settings.jwt_secret.get_secret_value(),
        lifetime_seconds=settings.jwt_expire_minutes * 60,
    )


def get_current_user_id(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    settings: SettingsDep,
) -> int:
    """Check the token. No database: the signature is the proof."""
    return authenticate(token, secret=settings.jwt_secret.get_secret_value())
