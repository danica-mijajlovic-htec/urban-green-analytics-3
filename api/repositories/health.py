from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.repositories.session import get_session


class DatabaseUnavailableError(Exception):
    """The database could not be reached."""


class HealthRepository:
    """Asks the database whether it answers."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ping(self) -> None:
        try:
            self._session.execute(text("SELECT 1"))
        except SQLAlchemyError as error:
            raise DatabaseUnavailableError from error


def get_health_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HealthRepository:
    return HealthRepository(session)
