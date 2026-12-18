import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

# the algorithm is fixed and never read from the token
ALGORITHM = "HS256"

password_hasher = PasswordHash.recommended()  # Argon2id, salted
# keep response times consistent for unknown emails
DUMMY_HASH = password_hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(user_id: int, *, secret: str, expires_in: int, now: int) -> str:
    claims = {"sub": str(user_id), "iat": now, "exp": now + expires_in}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def read_user_id(token: str, secret: str) -> int | None:
    # The user id in a valid token or None for any token we don't accept
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return int(claims["sub"])
    except (InvalidTokenError, ValueError):
        return None
