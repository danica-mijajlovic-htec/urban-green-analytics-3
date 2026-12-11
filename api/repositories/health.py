from typing import Annotated

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.database import get_session


class HealthRepository:
    def __init__(self, session: Session):
        self.session = session

    def ping(self) -> None:
        self.session.execute(text("SELECT 1"))


def get_health_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HealthRepository:
    return HealthRepository(session)
