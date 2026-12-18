from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from starlette.authentication import (
    AuthCredentials,
    AuthenticationBackend,
    AuthenticationError,
    BaseUser,
)
from starlette.requests import HTTPConnection

from api.config import get_settings
from api.data_access.auth import AuthRepository, get_auth_repository
from api.models import User
from api.security import decode_access_token

AUTH_ERROR_MESSAGE = "Invalid authentication credentials."

PUBLIC_PATHS = frozenset(
    {
        "/health",
        "/v1/login",
        "/docs",
        "/docs/oauth2-redirect",
        "/redoc",
        "/openapi.json",
    }
)

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="v1/login",
    auto_error=False,
)


@dataclass(frozen=True, slots=True)
class JWTUser(BaseUser):
    user_id: int

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def display_name(self) -> str:
        return str(self.user_id)

    @property
    def identity(self) -> str:
        return str(self.user_id)


class JWTAuthenticationBackend(AuthenticationBackend):
    async def authenticate(
        self,
        conn: HTTPConnection,
    ) -> tuple[AuthCredentials, BaseUser] | None:
        path = conn.scope["path"]
        root_path = conn.scope.get("root_path", "").rstrip("/")

        if root_path and path.startswith(f"{root_path}/"):
            path = path[len(root_path) :]

        if path in PUBLIC_PATHS:
            return None

        authorization = conn.headers.getlist("authorization")

        if len(authorization) != 1:
            raise AuthenticationError(AUTH_ERROR_MESSAGE)

        parts = authorization[0].split()

        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationError(AUTH_ERROR_MESSAGE)

        try:
            user_id = decode_access_token(parts[1], get_settings())
        except jwt.InvalidTokenError:
            raise AuthenticationError(AUTH_ERROR_MESSAGE) from None

        return AuthCredentials(["authenticated"]), JWTUser(user_id)


def get_current_user(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    repository: Annotated[AuthRepository, Depends(get_auth_repository)],
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=AUTH_ERROR_MESSAGE,
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not token or not isinstance(request.user, JWTUser):
        raise credentials_error

    user = repository.get_by_id(request.user.user_id)

    if user is None:
        raise credentials_error

    return user
