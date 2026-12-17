from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import User


class UserAuthRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        # Deleted users are hidden by the soft-delete filter.
        return self.session.scalar(select(User).where(func.lower(User.email) == email))


def get_user_auth_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserAuthRepository:
    return UserAuthRepository(session)
