from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from api.config import Settings

JWT_ALGORITHM = "HS256"

password_hasher = PasswordHash((Argon2Hasher(),))


def hash_password(password: str) -> str:
    """Hash a password using Argon2."""
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against a stored hash."""
    return password_hasher.verify(password, password_hash)


DUMMY_HASH = hash_password("dummy-password-not-used-by-any-account")


def create_access_token(user_id: int, settings: Settings) -> str:
    """Create a signed JWT access token for an authenticated user."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str, settings: Settings) -> int:
    """Validate an access token and return its user ID."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
    except (TypeError, ValueError, OverflowError):
        raise jwt.InvalidTokenError("Invalid token claims.") from None

    subject = payload["sub"]

    if (
        not isinstance(subject, str)
        or not subject.isascii()
        or not subject.isdecimal()
        or len(subject) > 19
    ):
        raise jwt.InvalidTokenError("Invalid token subject.")

    user_id = int(subject)

    if not 1 <= user_id <= 2**63 - 1:
        raise jwt.InvalidTokenError("Invalid token subject.")

    return user_id
