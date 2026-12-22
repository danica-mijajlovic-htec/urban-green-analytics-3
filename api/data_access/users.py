from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Farm, Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(
        self, email: str, *, include_deleted: bool = False
    ) -> User | None:
        return self.session.scalar(
            select(User)
            .where(User.email == email)
            .execution_options(include_deleted=include_deleted)
        )

    def get_user(self, user_id: int, *, include_deleted: bool = False) -> User | None:
        return self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(include_deleted=include_deleted)
        )

    def list_users(
        self,
        *,
        role: str | None,
        farm_id: int | None,
        include_deleted: bool,
        limit: int,
        offset: int,
    ) -> tuple[list[User], int]:
        conditions = []
        if not include_deleted:
            conditions.append(User.is_deleted.is_(False))
        if role is not None or farm_id is not None:
            assignment = (
                select(UserPermission.id)
                .join(Role, Role.id == UserPermission.role_id)
                .where(
                    UserPermission.user_id == User.id,
                    UserPermission.is_deleted.is_(False),
                )
            )
            if role is not None:
                assignment = assignment.where(Role.name == role)
            if farm_id is not None:
                assignment = assignment.where(UserPermission.farm_id == farm_id)
            conditions.append(assignment.exists())

        options = {"include_deleted": include_deleted}
        total = self.session.scalar(
            select(func.count(User.id)).where(*conditions).execution_options(**options)
        )
        users = self.session.scalars(
            select(User)
            .where(*conditions)
            .order_by(User.id)
            .limit(limit)
            .offset(offset)
            .execution_options(**options)
        ).all()
        return list(users), total or 0

    def list_permission_grants(self, user_id: int) -> tuple[PermissionGrant, ...]:
        """Load the active role and farm assignments of a user."""
        return self.grants_by_user([user_id]).get(user_id, ())

    def grants_by_user(
        self, user_ids: list[int]
    ) -> dict[int, tuple[PermissionGrant, ...]]:
        statement = (
            select(UserPermission.user_id, Role.name, UserPermission.farm_id)
            .select_from(UserPermission)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id.in_(user_ids),
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
        )
        grants: dict[int, list[PermissionGrant]] = {}
        for user_id, role, farm_id in self.session.execute(statement):
            grants.setdefault(user_id, []).append(PermissionGrant(role, farm_id))
        return {user_id: tuple(items) for user_id, items in grants.items()}

    def active_farm_ids(self, farm_ids: list[int]) -> set[int]:
        statement = select(Farm.id).where(
            Farm.id.in_(farm_ids), Farm.is_deleted.is_(False)
        )
        return set(self.session.scalars(statement))

    def lock_user_changes(self) -> None:
        """Make user changes run one at a time, until commit."""
        self.session.execute(
            select(Role.id).where(Role.name == "admin").with_for_update()
        )

    def add_user(self, values: dict[str, Any]) -> User:
        user = User(**values)
        self.session.add(user)
        self.session.flush()  # gives the new user its id
        return user

    def set_assignments(
        self,
        user_id: int,
        assignments: list[tuple[str, int | None]],
        now: int,
    ) -> None:
        """Sync active assignments while preserving unchanged grants."""
        wanted: set[tuple[int, int | None]] = set()

        role_names = {role_name for role_name, _ in assignments}
        role_ids = {
            name: role_id
            for name, role_id in self.session.execute(
                select(Role.name, Role.id).where(Role.name.in_(role_names))
            )
        }

        wanted = {(role_ids[role_name], farm_id) for role_name, farm_id in assignments}

        rows = self.session.scalars(
            select(UserPermission).where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
            )
        )

        for row in rows:
            key = (row.role_id, row.farm_id)
            if key in wanted:
                wanted.remove(key)
            else:
                row.is_deleted = True
                row.updated_at = now

        for role_id, farm_id in wanted:
            self.session.add(
                UserPermission(
                    user_id=user_id,
                    role_id=role_id,
                    farm_id=farm_id,
                    created_at=now,
                    updated_at=now,
                )
            )

    def commit(self) -> None:
        self.session.commit()


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
