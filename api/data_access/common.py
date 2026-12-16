from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.errors import from_integrity_error


def commit_or_raise(session: Session):
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise from_integrity_error(exc) from exc


def flush_or_raise(session: Session) -> None:
    """Flush, and report a constraint violation as a client error."""
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise from_integrity_error(exc) from exc
