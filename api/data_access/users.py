from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_user(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))

    def get_permissions(self, user_id: int) -> list[tuple[str, int | None]]:
        rows = self.session.execute(
            select(Role.name, UserPermission.farm_id)
            .join(Role, UserPermission.role_id == Role.id)
            .where(UserPermission.user_id == user_id)
            .order_by(UserPermission.id)
        )
        return [(row.name, row.farm_id) for row in rows]


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
