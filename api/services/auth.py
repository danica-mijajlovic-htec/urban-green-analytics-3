from collections.abc import Callable
from typing import Any, Protocol

from api.exceptions import UnauthorizedError
from api.schemas.auth import TokenResponse
from api.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    verify_against_dummy_hash,
    verify_password,
)
from api.services.clock import now_epoch

# Nothing real is longer than this. Refusing early means nobody can
# make the server hash a huge password.
MAX_EMAIL_LENGTH = 254
MAX_PASSWORD_LENGTH = 1000


class AuthStore(Protocol):
    def find_user_by_email(self, email: str) -> Any | None: ...


def authenticate(token: str | None, *, secret: str) -> int:
    """Return the id of the user the token was issued to."""
    if not token:
        raise _not_authenticated()
    try:
        return decode_access_token(token, secret=secret)
    except InvalidTokenError:
        raise _not_authenticated() from None


class AuthService:
    def __init__(
        self,
        store: AuthStore,
        *,
        secret: str,
        lifetime_seconds: int,
        clock: Callable[[], int] = now_epoch,
    ) -> None:
        self.store = store
        self.secret = secret
        self.lifetime_seconds = lifetime_seconds
        self.clock = clock

    def login(self, email: str, password: str) -> TokenResponse:
        email = email.strip().lower()
        if len(email) > MAX_EMAIL_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
            raise _wrong_credentials()
        user = self.store.find_user_by_email(email)
        if user is None:
            # Same work as a real check, so the timing doesn't tell.
            verify_against_dummy_hash(password)
            raise _wrong_credentials()
        if not verify_password(password, user.password_hash):
            raise _wrong_credentials()
        token = create_access_token(
            user.id,
            secret=self.secret,
            lifetime_seconds=self.lifetime_seconds,
            now=self.clock(),
        )
        return TokenResponse(access_token=token, expires_in=self.lifetime_seconds)


def _not_authenticated() -> UnauthorizedError:
    return UnauthorizedError("Not authenticated.")


def _wrong_credentials() -> UnauthorizedError:
    # One message for a wrong email and a wrong password.
    return UnauthorizedError("Incorrect email or password.")
