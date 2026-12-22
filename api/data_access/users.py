from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Farm, Role, User, UserPermission

RoleOnFarm = tuple[int, int | None]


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

    def list_users(
        self, *, deactivated: bool, limit: int, offset: int
    ) -> tuple[list[User], int]:
        condition = User.is_deleted.is_(deactivated)
        total = self.session.scalar(
            select(func.count(User.id))
            .where(condition)
            .execution_options(include_deleted=True)
        )
        users = self.session.scalars(
            select(User)
            .where(condition)
            .order_by(User.id)
            .limit(limit)
            .offset(offset)
            .execution_options(include_deleted=True)
        ).all()
        return list(users), total or 0

    def find_any_user(self, user_id: int) -> User | None:
        """A user, active or deactivated."""
        return self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(include_deleted=True)
        )

    def find_any_user_by_email(self, email: str) -> User | None:
        """A user with this email, active or deactivated."""
        return self.session.scalar(
            select(User)
            .where(User.email == email)
            .execution_options(include_deleted=True)
        )

    def grants_by_user(
        self, user_ids: Sequence[int]
    ) -> dict[int, list[PermissionGrant]]:
        """The active grants of several users, in one query."""
        rows = self.session.execute(
            select(UserPermission.user_id, Role.name, UserPermission.farm_id)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id.in_(user_ids),
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
            .order_by(UserPermission.user_id, UserPermission.farm_id)
        )
        grants: dict[int, list[PermissionGrant]] = {user_id: [] for user_id in user_ids}
        for user_id, role, farm_id in rows:
            grants[user_id].append(PermissionGrant(role=role, farm_id=farm_id))
        return grants

    def role_ids(self) -> dict[str, int]:
        """Active roles, by name."""
        rows = self.session.execute(
            select(Role.name, Role.id).where(Role.is_deleted.is_(False))
        )
        return {name: role_id for name, role_id in rows}

    def active_farm_ids(self, farm_ids: set[int]) -> set[int]:
        """The farms among farm_ids that exist and aren't deleted."""
        return set(
            self.session.scalars(
                select(Farm.id).where(
                    Farm.id.in_(farm_ids),
                    Farm.is_deleted.is_(False),
                )
            )
        )

    def lock_admin_ids(self) -> set[int]:
        """Users who are active admins, locked until the commit.

        A second request that removes an admin waits here, then sees
        the first one's change. SQLite ignores the lock.
        """
        return set(
            self.session.scalars(
                select(UserPermission.user_id)
                .join(Role, Role.id == UserPermission.role_id)
                .join(User, User.id == UserPermission.user_id)
                .where(
                    Role.name == "admin",
                    Role.is_deleted.is_(False),
                    UserPermission.is_deleted.is_(False),
                    User.is_deleted.is_(False),
                )
                .with_for_update(of=UserPermission)
            )
        )

    def add_user(
        self, values: dict[str, Any], grants: Sequence[RoleOnFarm], now: int
    ) -> User:
        user = User(**values, is_deleted=False, created_at=now, updated_at=now)
        self.session.add(user)
        self.session.flush()  # gives the user an id for the grants
        self._add_grants(user.id, grants, now)
        self.session.commit()
        return user

    def replace_grants(
        self, user: User, grants: Sequence[RoleOnFarm], now: int
    ) -> None:
        self._revoke_grants(user.id, now)
        self._add_grants(user.id, grants, now)
        user.updated_at = now
        self.session.commit()

    def deactivate_user(self, user: User, now: int) -> None:
        user.is_deleted = True
        user.updated_at = now
        self._revoke_grants(user.id, now)
        self.session.commit()

    def reactivate_user(
        self,
        user: User,
        grants: Sequence[RoleOnFarm],
        password_hash: str,
        now: int,
    ) -> None:
        user.is_deleted = False
        user.password_hash = password_hash
        user.updated_at = now
        self._add_grants(user.id, grants, now)
        self.session.commit()

    def _add_grants(self, user_id: int, grants: Sequence[RoleOnFarm], now: int) -> None:
        self.session.add_all(
            UserPermission(
                user_id=user_id,
                role_id=role_id,
                farm_id=farm_id,
                is_deleted=False,
                created_at=now,
                updated_at=now,
            )
            for role_id, farm_id in grants
        )

    def _revoke_grants(self, user_id: int, now: int) -> None:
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


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
