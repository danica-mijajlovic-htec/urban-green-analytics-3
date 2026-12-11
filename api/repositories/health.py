"""Data access for the health check."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.exceptions import DatabaseUnavailableError


class SqlHealthRepository:
    """Asks the database whether it is there."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ping(self) -> None:
        """Run the cheapest possible query.

        Raises DatabaseUnavailableError if it fails, so the layers
        above never see a SQLAlchemy exception.
        """
        try:
            self._session.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise DatabaseUnavailableError from exc
