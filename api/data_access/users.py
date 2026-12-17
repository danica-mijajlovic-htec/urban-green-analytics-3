from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_user_by_email(self, email: str) -> User | None:
        # Deleted users are hidden by the default soft-delete filter,
        # so they can't log in.
        return self.session.scalar(
            select(User).where(User.email == email, User.is_deleted.is_(False))
        )


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
