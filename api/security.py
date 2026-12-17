import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ALGORITHM = "HS256"
REQUIRED_CLAIMS = ["sub", "iat", "exp"]

# The defaults are Argon2id with the parameters of RFC 9106.
_hasher = PasswordHasher()

# Checked when an email is unknown, so that a login takes about as
# long whether or not the account exists.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


class InvalidTokenError(Exception):
    """The token is expired, altered, incomplete or not ours."""


def hash_password(password: str) -> str:
    """Salted Argon2id hash, safe to store."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def verify_against_dummy_hash(password: str) -> None:
    """Spend the time of a real check when there is no account."""
    verify_password(password, _DUMMY_HASH)


def create_access_token(
    user_id: int, *, secret: str, lifetime_seconds: int, now: int
) -> str:
    claims = {"sub": str(user_id), "iat": now, "exp": now + lifetime_seconds}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, *, secret: str) -> int:
    """Return the user id, or raise InvalidTokenError."""
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": REQUIRED_CLAIMS},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise InvalidTokenError from None
