from typing import Any, Protocol

import jwt
from pydantic import SecretStr

from api.exceptions import UnauthorizedError
from api.schemas.auth import Token
from api.services.clock import now_epoch
from api.services.passwords import hash_password, verify_password

ALGORITHM = "HS256"
INVALID_CREDENTIALS = "Invalid email or password."
INVALID_TOKEN = "The access token is missing, invalid or expired."

DUMMY_HASH = hash_password("not-a-real-pasword")


class UserStore(Protocol):
    def get_user_by_email(self, email: str) -> Any | None: ...


class AuthService:
    def __init__(
        self,
        store: UserStore,
        secret: SecretStr,
        lifetime_minutes: int,
        clock=now_epoch,
    ) -> None:
        self.store = store
        self.secret = secret
        self.lifetime_seconds = lifetime_minutes * 60
        self.clock = clock

    def login(self, email: str, password: str) -> Token:
        user = self.store.get_user_by_email(email.strip().lower())
        password_hash = user.password_hash if user else DUMMY_HASH
        password_ok = verify_password(password, password_hash)
        if user is None or not password_ok:
            raise UnauthorizedError(INVALID_CREDENTIALS)
        token = create_access_token(
            user.id, self.secret, self.clock(), self.lifetime_seconds
        )
        return Token(access_token=token, expires_in=self.lifetime_seconds)


def create_access_token(
    user_id: int, secret: SecretStr, now: int, lifetime_seconds: int
) -> str:
    claims = {"sub": str(user_id), "iat": now, "exp": now + lifetime_seconds}
    return jwt.encode(claims, secret.get_secret_value(), algorithm=ALGORITHM)


def read_access_token(token: str, secret: SecretStr) -> int:
    try:
        claims = jwt.decode(
            token,
            secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise UnauthorizedError(INVALID_TOKEN) from error
