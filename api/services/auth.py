from typing import Protocol

from api.identity import normalize_email
from api.models import User
from api.security import DUMMY_HASH, verify_password


class AuthStore(Protocol):
    def get_by_email(self, email: str) -> User | None: ...


def authenticate_user(
    repository: AuthStore,
    email: str,
    password: str,
) -> User | None:
    user = repository.get_by_email(normalize_email(email))

    password_hash = user.password_hash if user is not None else DUMMY_HASH

    password_valid = verify_password(password, password_hash)

    if user is None or not password_valid:
        return None

    return user
