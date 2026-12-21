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

    def get_permissions(self, user_id: int) -> list[tuple[int | None, str]]:
        """The user's permissions as (farm id, role name) pairs."""
        rows = self.session.execute(
            select(UserPermission.farm_id, Role.name)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
        )
        return [(farm_id, role_name) for farm_id, role_name in rows]


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
