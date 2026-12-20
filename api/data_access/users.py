from typing import Annotated

from fastapi import Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import Farm, Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_user(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))

    def list_permissions(self, user_id: int) -> list[tuple[str, int | None]]:
        """(role name, farm id) of each permission the user holds.

        Deleted permissions, roles and farms are left out, so a deleted
        farm grants nothing. The conditions are explicit because this
        is a column query and must not depend on the global filter.
        """
        rows = self.session.execute(
            select(Role.name, UserPermission.farm_id)
            .select_from(UserPermission)
            .join(Role, Role.id == UserPermission.role_id)
            .outerjoin(Farm, Farm.id == UserPermission.farm_id)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
                or_(
                    UserPermission.farm_id.is_(None),
                    Farm.is_deleted.is_(False),
                ),
            )
            .order_by(UserPermission.id)
        ).all()
        return [(name, farm_id) for name, farm_id in rows]


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
