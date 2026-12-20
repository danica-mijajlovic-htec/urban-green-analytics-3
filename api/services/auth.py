from collections.abc import Callable
from typing import Any, Protocol

import jwt
from pwdlib import PasswordHash

from api.authorization import Permission, Principal
from api.exceptions import UnauthorizedError
from api.schemas.auth import Token
from api.services.clock import now_epoch
from api.services.passwords import password_hash

ALGORITHM = "HS256"
BAD_CREDENTIALS = "Incorrect email or password."
BAD_TOKEN = "The token is missing, invalid or expired."

# Checked when the email is unknown, so that answer takes as long as a
# wrong password and doesn't reveal which emails exist.
DUMMY_HASH = password_hash.hash("not-a-real-password")


class UserStore(Protocol):
    def find_user_by_email(self, email: str) -> Any | None: ...

    def get_user(self, user_id: int) -> Any | None: ...

    def list_permissions(self, user_id: int) -> list[tuple[str, int | None]]: ...


class AuthService:
    def __init__(
        self,
        store: UserStore,
        *,
        secret: str,
        token_minutes: int,
        clock: Callable[[], int] = now_epoch,
        hasher: PasswordHash = password_hash,
    ) -> None:
        self.store = store
        self.secret = secret
        self.token_minutes = token_minutes
        self.clock = clock
        self.hasher = hasher

    def login(self, email: str, password: str) -> Token:
        user = self.store.find_user_by_email(email.strip().lower())
        if user is None:
            self.hasher.verify(password, DUMMY_HASH)
            raise UnauthorizedError(BAD_CREDENTIALS)
        if not self.hasher.verify(password, user.password_hash):
            raise UnauthorizedError(BAD_CREDENTIALS)
        now = self.clock()
        expires_in = self.token_minutes * 60
        claims = {"sub": str(user.id), "iat": now, "exp": now + expires_in}
        token = jwt.encode(claims, self.secret, algorithm=ALGORITHM)
        return Token(access_token=token, expires_in=expires_in)

    def current_user(self, token: str | None) -> Any:
        if not token:
            raise UnauthorizedError(BAD_TOKEN)
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[ALGORITHM],
                options={"require": ["sub", "iat", "exp"]},
            )
            user_id = int(claims["sub"])
        except (jwt.InvalidTokenError, ValueError):
            raise UnauthorizedError(BAD_TOKEN) from None
        user = self.store.get_user(user_id)
        if user is None:
            raise UnauthorizedError(BAD_TOKEN)
        return user

    def principal_for(self, user: Any) -> Principal:
        """What the user may do, from their permission rows."""
        rows = self.store.list_permissions(user.id)
        return Principal(
            user.id,
            tuple(Permission(role=role, farm_id=farm_id) for role, farm_id in rows),
        )
