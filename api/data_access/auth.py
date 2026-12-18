from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import User


class AuthRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_by_id(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))


def get_auth_repository(
    session: Annotated[Session, Depends(get_session)],
) -> AuthRepository:
    return AuthRepository(session)
