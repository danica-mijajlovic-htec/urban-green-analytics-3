from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Farm, Role, User, UserPermission


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    @contextmanager
    def transaction(self) -> Iterator[None]:
        try:
            yield
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_user(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))

    def list_users(
        self,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[User], int]:
        total = self.session.scalar(select(func.count()).select_from(User))

        statement = select(User).order_by(User.id).limit(limit).offset(offset)

        users = list(self.session.scalars(statement).all())

        return users, total or 0

    def email_exists(self, email: str) -> bool:
        statement = (
            select(User.id)
            .where(User.email == email)
            .execution_options(include_deleted=True)
            .limit(1)
        )

        return self.session.scalar(statement) is not None

    def list_permission_grants(
        self,
        user_id: int,
    ) -> tuple[PermissionGrant, ...]:
        return self.list_permission_grants_for_users([user_id]).get(user_id, ())

    def list_permission_grants_for_users(
        self,
        user_ids: Sequence[int],
    ) -> dict[int, tuple[PermissionGrant, ...]]:
        """Load active assignments for multiple users in one query."""

        if not user_ids:
            return {}

        statement = (
            select(
                UserPermission.user_id,
                Role.name,
                UserPermission.farm_id,
            )
            .select_from(UserPermission)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                UserPermission.user_id.in_(user_ids),
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
            )
            .order_by(UserPermission.user_id, UserPermission.id)
        )

        grants: dict[int, list[PermissionGrant]] = {}

        for user_id, role, farm_id in self.session.execute(statement):
            grants.setdefault(user_id, []).append(
                PermissionGrant(role=role, farm_id=farm_id)
            )

        return {user_id: tuple(permissions) for user_id, permissions in grants.items()}

    def get_active_farm_ids(
        self,
        farm_ids: Collection[int],
    ) -> set[int]:
        if not farm_ids:
            return set()

        statement = select(Farm.id).where(Farm.id.in_(farm_ids))

        return set(self.session.scalars(statement))

    def get_role_ids(
        self,
        role_names: Collection[str],
    ) -> dict[str, int]:
        if not role_names:
            return {}

        statement = select(Role.name, Role.id).where(Role.name.in_(role_names))

        return dict(self.session.execute(statement).all())

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> User:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=password_hash,
            created_at=now,
            updated_at=now,
            is_deleted=False,
        )

        self.session.add(user)
        self.session.flush()

        self._insert_permissions(user.id, assignments, now)

        return user

    def _insert_permissions(
        self,
        user_id: int,
        assignments: Collection[tuple[int, int | None]],
        now: int,
    ) -> None:
        if not assignments:
            return

        self.session.execute(
            insert(UserPermission),
            [
                {
                    "user_id": user_id,
                    "role_id": role_id,
                    "farm_id": farm_id,
                    "created_at": now,
                    "updated_at": now,
                    "is_deleted": False,
                }
                for role_id, farm_id in assignments
            ],
        )

    def replace_permissions(
        self,
        user: User,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> None:
        statement = (
            select(
                UserPermission.id,
                UserPermission.role_id,
                UserPermission.farm_id,
            )
            .where(
                UserPermission.user_id == user.id,
                UserPermission.is_deleted.is_(False),
            )
            .order_by(UserPermission.id)
        )

        remaining = set(assignments)
        removed_ids: list[int] = []

        for permission_id, role_id, farm_id in self.session.execute(statement):
            assignment = (role_id, farm_id)

            if assignment in remaining:
                remaining.remove(assignment)
            else:
                removed_ids.append(permission_id)

        if removed_ids:
            self.session.execute(
                update(UserPermission)
                .where(UserPermission.id.in_(removed_ids))
                .values(is_deleted=True, updated_at=now)
            )

        self._insert_permissions(user.id, remaining, now)

        if removed_ids or remaining:
            user.updated_at = now

    def _delete_active_permissions(self, user_id: int, now: int) -> None:
        self.session.execute(
            update(UserPermission)
            .where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
            )
            .values(is_deleted=True, updated_at=now)
        )

    def deactivate_user(self, user: User, now: int) -> None:
        self._delete_active_permissions(user.id, now)

        user.is_deleted = True
        user.updated_at = now

    def reactivate_user(
        self,
        user: User,
        *,
        full_name: str,
        password_hash: str,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> None:
        self._delete_active_permissions(user.id, now)

        user.full_name = full_name
        user.password_hash = password_hash
        user.is_deleted = False
        user.updated_at = now

        self._insert_permissions(user.id, assignments, now)

    def has_other_admin(self, user_id: int) -> bool:
        statement = (
            select(User.id)
            .join(UserPermission, UserPermission.user_id == User.id)
            .join(Role, Role.id == UserPermission.role_id)
            .where(
                User.id != user_id,
                User.is_deleted.is_(False),
                UserPermission.is_deleted.is_(False),
                Role.is_deleted.is_(False),
                Role.name == "admin",
                UserPermission.farm_id.is_(None),
            )
        )

        return bool(self.session.scalar(select(statement.exists())))

    def lock_admin_role(self) -> bool:
        statement = (
            select(Role.id)
            .where(
                Role.name == "admin",
                Role.is_deleted.is_(False),
            )
            .with_for_update()
        )

        return self.session.scalar(statement) is not None

    def get_user_by_email_for_update(self, email: str) -> User | None:
        statement = (
            select(User)
            .where(User.email == email)
            .with_for_update()
            .execution_options(
                include_deleted=True,
                populate_existing=True,
            )
        )

        return self.session.scalar(statement)

    def get_user_for_update(self, user_id: int) -> User | None:
        statement = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self.session.scalar(statement)


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
