from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.authorization_types import PermissionGrant
from api.db import get_session
from api.models import Farm, Role, User, UserPermission

ADMIN = "admin"

Grants = tuple[PermissionGrant, ...]


class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_user(self, user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.id == user_id))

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

    def list_permission_grants_for_users(
        self, user_ids: list[int]
    ) -> dict[int, Grants]:
        """Active grants of many users, loaded in one query."""
        found: dict[int, list[PermissionGrant]] = {id_: [] for id_ in user_ids}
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
        for user_id, role, farm_id in self.session.execute(statement):
            found[user_id].append(PermissionGrant(role=role, farm_id=farm_id))
        return {user_id: tuple(grants) for user_id, grants in found.items()}

    # User management

    def list_users(
        self, *, limit: int, offset: int, deactivated: bool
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

    def get_user_any_state(self, user_id: int) -> User | None:
        """The user, active or deactivated."""
        return self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(include_deleted=True)
        )

    def find_user_by_email_any_state(self, email: str) -> User | None:
        """The user with this email, active or deactivated."""
        return self.session.scalar(
            select(User)
            .where(User.email == email)
            .execution_options(include_deleted=True)
        )

    def existing_farm_ids(self, farm_ids: set[int]) -> set[int]:
        """The ones of `farm_ids` that exist and are not deleted."""
        if not farm_ids:
            return set()
        return set(self.session.scalars(select(Farm.id).where(Farm.id.in_(farm_ids))))

    def lock_active_admins(self) -> set[int]:
        """Ids of active admins, locked until the transaction ends.

        Two admins changing themselves at the same moment then run one
        after the other, so they can't both remove the last admin.
        """
        statement = (
            select(UserPermission.user_id)
            .join(Role, Role.id == UserPermission.role_id)
            .join(User, User.id == UserPermission.user_id)
            .where(
                Role.name == ADMIN,
                UserPermission.farm_id.is_(None),
                UserPermission.is_deleted.is_(False),
                User.is_deleted.is_(False),
            )
            .with_for_update(of=UserPermission)
        )
        return set(self.session.scalars(statement))

    def add_user(self, values: dict[str, Any], grants: Grants) -> User:
        user = User(**values)
        self.session.add(user)
        self.session.flush()  # gives the new user its id
        self._add_grants(user.id, grants, values["created_at"])
        self.session.commit()
        return user

    def update_user(
        self, user_id: int, values: dict[str, Any], grants: Grants | None, now: int
    ) -> User | None:
        user = self.get_user(user_id)
        if user is None:
            return None
        for field, value in values.items():
            setattr(user, field, value)
        if grants is not None:
            self._replace_grants(user_id, grants, now)
        self.session.commit()
        return user

    def deactivate_user(self, user_id: int, now: int) -> None:
        user = self.get_user(user_id)
        if user is None:
            return
        user.is_deleted = True
        user.updated_at = now
        self._replace_grants(user_id, (), now)
        self.session.commit()

    def reactivate_user(
        self, user_id: int, password_hash: str, grants: Grants, now: int
    ) -> User | None:
        user = self.get_user_any_state(user_id)
        if user is None or not user.is_deleted:
            return None
        user.is_deleted = False
        user.password_hash = password_hash
        user.updated_at = now
        self._add_grants(user_id, grants, now)
        self.session.commit()
        return user

    def _replace_grants(self, user_id: int, grants: Grants, now: int) -> None:
        """Delete the grants that are gone and add the new ones.

        A grant that stays keeps its row and its created_at.
        """
        wanted = set(grants)
        kept = set()
        current = self.session.execute(
            select(UserPermission, Role.name)
            .join(Role, Role.id == UserPermission.role_id)
            .where(UserPermission.user_id == user_id)
        ).all()
        for permission, role in current:
            grant = PermissionGrant(role=role, farm_id=permission.farm_id)
            if grant in wanted:
                kept.add(grant)
            else:
                permission.is_deleted = True
                permission.updated_at = now
        self._add_grants(user_id, tuple(wanted - kept), now)

    def _add_grants(self, user_id: int, grants: Grants, now: int) -> None:
        role_ids = dict(self.session.execute(select(Role.name, Role.id)).all())
        for grant in grants:
            self.session.add(
                UserPermission(
                    user_id=user_id,
                    farm_id=grant.farm_id,
                    role_id=role_ids[grant.role],
                    created_at=now,
                    updated_at=now,
                    is_deleted=False,
                )
            )


def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return UserRepository(session)
