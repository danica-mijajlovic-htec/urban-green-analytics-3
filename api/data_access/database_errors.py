from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from api.errors import ApplicationError, ErrorCode


@contextmanager
def database_operation(session: Session) -> Iterator[None]:
    """Translate expected database errors and roll back failed work."""
    try:
        yield

    except IntegrityError as error:
        session.rollback()

        sqlstate = getattr(error.orig, "sqlstate", None)
        diagnostics = getattr(error.orig, "diag", None)
        constraint = getattr(diagnostics, "constraint_name", None)

        if sqlstate == "23505":
            messages = {
                "farms_name_key": "A farm with this name already exists.",
                "crops_name_key": "A crop with this name already exists.",
                "sensors_serial_number_key": (
                    "A sensor with this serial number already exists."
                ),
            }

            raise ApplicationError(
                ErrorCode.DUPLICATE_RESOURCE,
                messages.get(
                    constraint,
                    "A unique value is already in use.",
                ),
            ) from error

        if sqlstate == "23503":
            raise ApplicationError(
                ErrorCode.INVALID_REFERENCE,
                "A referenced resource does not exist.",
            ) from error

        if sqlstate == "23514":
            raise ApplicationError(
                ErrorCode.VALIDATION_ERROR,
                "Data violates a database constraint.",
            ) from error

        raise

    except DBAPIError as error:
        session.rollback()

        sqlstate = getattr(error.orig, "sqlstate", None)

        unavailable = (
            error.connection_invalidated
            or (sqlstate is not None and sqlstate.startswith("08"))
            or (isinstance(error, OperationalError) and sqlstate is None)
            or sqlstate == "57P01"
        )

        if unavailable:
            raise ApplicationError(
                ErrorCode.DATABASE_UNAVAILABLE,
                "Database is unavailable.",
            ) from error

        raise

    except Exception:
        session.rollback()
        raise
