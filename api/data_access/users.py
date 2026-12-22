from collections.abc import Mapping, Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Farm, Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def find_user_including_deleted(self, email: str) -> User | None:
        return self.session.scalar(
            select(User)
            .where(User.email == email)
            .execution_options(include_deleted=True)
        )

    def get_user(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))

    def list_users(self, *, limit: int, offset: int) -> tuple[list[User], int]:
        total = self.session.scalar(
            select(func.count(User.id)).where(User.is_deleted.is_(False))
        )
        users = self.session.scalars(
            select(User)
            .where(User.is_deleted.is_(False))
            .order_by(User.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return list(users), total or 0

    def list_permission_grants(
        self,
        user_id: int,
    ) -> tuple[PermissionGrant, ...]:
        # Load the active role and farm assignments of a user.
        return self.grants_by_user([user_id]).get(user_id, ())

    def grants_by_user(
        self, user_ids: Sequence[int]
    ) -> dict[int, tuple[PermissionGrant, ...]]:
        # Like list_permission_grants, but for users in one query.
        statement = (
            select(UserPermission.user_id, Role.name, UserPermission.farm_id)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id.in_(user_ids),
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
            .order_by(UserPermission.id)
        )
        grants: dict[int, list[PermissionGrant]] = {}
        for user_id, role, farm_id in self.session.execute(statement):
            grants.setdefault(user_id, []).append(PermissionGrant(role, farm_id))
        return {user_id: tuple(items) for user_id, items in grants.items()}

    def existing_farm_ids(self, farm_ids: Sequence[int]) -> set[int]:
        return set(
            self.session.scalars(
                select(Farm.id).where(Farm.id.in_(farm_ids), Farm.is_deleted.is_(False))
            )
        )

    def lock_active_admins(self) -> set[int]:
        """Ids of active admins, locked until the transaction ends.

        Locked in the same order so two admins removing each other
        wait instead of both succeeding.
        """
        statement = (
            select(UserPermission.user_id)
            .join(Role, Role.id == UserPermission.role_id)
            .join(User, User.id == UserPermission.user_id)
            .where(
                Role.name == "admin",
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
                User.is_deleted.is_(False),
            )
            .order_by(UserPermission.id)
            .with_for_update(of=UserPermission)
        )
        return set(self.session.scalars(statement))

    def add_user(
        self,
        values: dict[str, Any],
        assignments: Mapping[str, Sequence[int]],
        now: int,
    ) -> User | None:
        """Create user and assignments, or None if email exists."""
        user = User(**values, created_at=now, updated_at=now)
        self.session.add(user)
        try:
            self.session.flush()
        except IntegrityError:
            # Someone took the email after the service checked it.
            self.session.rollback()
            return None
        self._add_assignments(user.id, assignments, now)
        self.session.commit()
        return user

    def restore_user(
        self,
        user_id: int,
        values: dict[str, Any],
        assignments: Mapping[str, Sequence[int]],
        now: int,
    ) -> User:
        user = self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(include_deleted=True)
        )
        for field, value in values.items():
            setattr(user, field, value)
        user.is_deleted = False
        user.updated_at = now
        self._delete_assignments(user_id, now)
        self._add_assignments(user_id, assignments, now)
        self.session.commit()
        return user

    def replace_assignments(
        self, user_id: int, assignments: Mapping[str, Sequence[int]], now: int
    ) -> None:
        user = self.get_user(user_id)
        user.updated_at = now
        self._delete_assignments(user_id, now)
        self._add_assignments(user_id, assignments, now)
        self.session.commit()

    def deactivate_user(self, user_id: int, now: int) -> None:
        user = self.get_user(user_id)
        user.is_deleted = True
        user.updated_at = now
        self._delete_assignments(user_id, now)
        self.session.commit()

    def _delete_assignments(self, user_id: int, now: int) -> None:
        # A bulk UPDATE skips ORM events, so updated_at is set here too.
        self.session.execute(
            update(UserPermission)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
            )
            .values(is_deleted=True, updated_at=now)
            .execution_options(synchronize_session=False)
        )

    def _add_assignments(
        self, user_id: int, assignments: Mapping[str, Sequence[int]], now: int
    ) -> None:
        roles = self.session.execute(
            select(Role.name, Role.id).where(
                Role.name.in_(list(assignments)), Role.is_deleted.is_(False)
            )
        )
        role_ids = {name: role_id for name, role_id in roles}
        # An admin has one row with no farm.
        self.session.add_all(
            UserPermission(
                user_id=user_id,
                role_id=role_ids[role],
                farm_id=farm_id,
                created_at=now,
                updated_at=now,
            )
            for role, farm_ids in assignments.items()
            for farm_id in farm_ids or [None]
        )


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
