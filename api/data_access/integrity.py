from typing import NoReturn

from sqlalchemy.exc import IntegrityError

from api.errors import ConflictError


def raise_conflict(error: IntegrityError, messages: dict[str, str]) -> NoReturn:
    """Raise ConflictError if a known unique constraint failed."""

    diag = getattr(error.orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    if constraint in messages:
        raise ConflictError(messages[constraint]) from error
    raise error
