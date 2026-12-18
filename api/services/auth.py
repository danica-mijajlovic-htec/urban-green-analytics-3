from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import UnauthorizedError
from api.schemas.auth import Token
from api.services.clock import now_epoch
from api.services.security import (
    DUMMY_HASH,
    create_access_token,
    normalize_email,
    verify_password,
)


class UserStore(Protocol):
    def find_user_by_email(self, email: str) -> Any | None: ...


class AuthService:
    def __init__(
        self,
        store: UserStore,
        *,
        secret: str,
        expire_minutes: int,
        clock: Callable[[], int] = now_epoch,
    ) -> None:
        self.store = store
        self.secret = secret
        self.expire_minutes = expire_minutes
        self.clock = clock

    def login(self, email: str, password: str) -> Token:
        user = self.store.find_user_by_email(normalize_email(email))
        if user is None:
            verify_password(password, DUMMY_HASH)
            raise _invalid_credentials()
        if not verify_password(password, user.password_hash):
            raise _invalid_credentials()
        expires_in = self.expire_minutes * 60
        access_token = create_access_token(
            user.id, secret=self.secret, expires_in=expires_in, now=self.clock()
        )
        return Token(access_token=access_token, expires_in=expires_in)


def _invalid_credentials() -> UnauthorizedError:
    # the same message for a wrong email and a wrong password
    return UnauthorizedError("Incorrect email or password.")
