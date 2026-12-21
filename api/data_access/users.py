from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        """An active user with this email, for logging in."""
        return self.session.scalar(
            select(User).where(User.email == email, User.is_deleted.is_(False))
        )

    def get_user(self, user_id: int) -> User | None:
        """An active user, for checking a token."""
        return self.session.scalar(
            select(User).where(User.id == user_id, User.is_deleted.is_(False))
        )

    def list_permission_grants(
        self,
        user_id: int,
    ) -> tuple[PermissionGrant, ...]:
        """Load the active role and farm assignments of a user."""

        statement = (
            select(Role.name, UserPermission.farm_id)
            .select_from(UserPermission)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
        )

        return tuple(
            PermissionGrant(role=role, farm_id=farm_id)
            for role, farm_id in self.session.execute(statement)
        )


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
