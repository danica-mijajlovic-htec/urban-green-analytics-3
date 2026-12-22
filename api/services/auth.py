import hmac
from collections.abc import Callable
from typing import Any, Protocol

import jwt
from pwdlib import PasswordHash

from api.email_utils import normalize_email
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


def credential_stamp(
    secret: str,
    user_id: str,
    stored_hash: str,
) -> str:
    """Bind an access token to the user's current credentials."""
    key = hmac.digest(
        secret.encode(),
        b"urban-green/credential-stamp/v1",
        "sha256",
    )

    data = f"{user_id}:{stored_hash}".encode()

    return hmac.digest(key, data, "sha256").hex()


class UserStore(Protocol):
    def find_user_by_email(self, email: str) -> Any | None: ...

    def get_user(self, user_id: int) -> Any | None: ...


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
        user = self.store.find_user_by_email(normalize_email(email))
        if user is None:
            self.hasher.verify(password, DUMMY_HASH)
            raise UnauthorizedError(BAD_CREDENTIALS)
        if not self.hasher.verify(password, user.password_hash):
            raise UnauthorizedError(BAD_CREDENTIALS)
        now = self.clock()
        expires_in = self.token_minutes * 60
        claims = {
            "sub": str(user.id),
            "iat": now,
            "exp": now + expires_in,
            "cred": credential_stamp(
                self.secret,
                str(user.id),
                user.password_hash,
            ),
        }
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
                options={"require": ["sub", "iat", "exp", "cred"]},
            )
            user_id = int(claims["sub"])
        except (jwt.InvalidTokenError, ValueError):
            raise UnauthorizedError(BAD_TOKEN) from None
        stamp = claims["cred"]

        if not isinstance(stamp, str) or not stamp.isascii():
            raise UnauthorizedError(BAD_TOKEN)

        user = self.store.get_user(user_id)

        if user is None:
            raise UnauthorizedError(BAD_TOKEN)

        expected_stamp = credential_stamp(
            self.secret,
            str(user.id),
            user.password_hash,
        )

        if not hmac.compare_digest(stamp, expected_stamp):
            raise UnauthorizedError(BAD_TOKEN)

        return user
