import logging
from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.db import get_session

logger = logging.getLogger(__name__)


class HealthRepository:
    def __init__(self, session: Session):
        self.session = session

    def is_database_reachable(self):
        try:
            self.session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            logger.exception("Database is unreachable")
            return False
        return True


def get_health_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HealthRepository:
    return HealthRepository(session)
