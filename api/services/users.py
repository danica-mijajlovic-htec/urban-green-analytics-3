from collections.abc import Callable
from typing import Any

from pwdlib import PasswordHash

from api.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from api.schemas.pagination import Page
from api.schemas.users import (
    RoleName,
    UserCreate,
    UserFilters,
    UserRead,
    UserRestore,
    UserUpdate,
)
from api.services.clock import now_epoch
from api.services.passwords import password_hash


class UserService:
    def __init__(
        self,
        store: Any,
        *,
        actor_id: int,
        clock: Callable[[], int] = now_epoch,
        hasher: PasswordHash = password_hash,
    ) -> None:
        self.store = store
        self.actor_id = actor_id
        self.clock = clock
        self.hasher = hasher

    def list_users(self, filters: UserFilters) -> Page[UserRead]:
        users, total = self.store.list_users(**filters.model_dump())
        grants = self.store.grants_by_user([user.id for user in users])
        return Page[UserRead](
            items=[_to_read(user, grants.get(user.id, ())) for user in users],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_user(self, user_id: int) -> UserRead:
        return self._read(self._existing(user_id))

    def create_user(self, data: UserCreate) -> UserRead:
        self._start_change()
        existing = self.store.find_user_by_email(data.email, include_deleted=True)
        if existing is not None:
            message = "The email is already in use."
            if existing.is_deleted:
                message = (
                    f"The email belongs to deactivated user {existing.id}. "
                    "Restore that account instead."
                )
            raise ConflictError(message)
        self._check_assignment(data.role, data.farm_ids)
        now = self.clock()
        user = self.store.add_user(
            {
                "email": data.email,
                "full_name": data.full_name,
                "password_hash": self._hash(data),
                "created_at": now,
                "updated_at": now,
                "is_deleted": False,
            }
        )
        return self._save(user, data.role, data.farm_ids, now)

    def update_user(self, user_id: int, data: UserUpdate) -> UserRead:
        self._start_change()
        user = self._existing(user_id)
        current = self._read(user)
        role = data.role or current.role
        farm_ids = current.farm_ids if data.farm_ids is None else data.farm_ids
        if user_id == self.actor_id and role != current.role:
            raise ConflictError("You cannot change your own role.")
        self._check_assignment(role, farm_ids)
        now = self.clock()
        user.updated_at = now
        return self._save(user, role, farm_ids, now)

    def deactivate_user(self, user_id: int) -> None:
        self._start_change()
        if user_id == self.actor_id:
            raise ConflictError("You cannot deactivate your own account.")
        user = self._existing(user_id)
        now = self.clock()
        user.is_deleted = True
        user.updated_at = now
        self.store.set_assignments(user_id, None, [], now)
        self.store.commit()

    def restore_user(self, user_id: int, data: UserRestore) -> UserRead:
        self._start_change()
        user = self.store.get_user(user_id, include_deleted=True)
        if user is None:
            raise _not_found(user_id)
        if not user.is_deleted:
            raise ConflictError("The account is already active.")
        self._check_assignment(data.role, data.farm_ids)
        now = self.clock()
        user.is_deleted = False
        user.updated_at = now
        user.password_hash = self._hash(data)
        return self._save(user, data.role, data.farm_ids, now)

    def _start_change(self) -> None:
        """Lock, then check that the caller is still an admin."""
        self.store.lock_user_changes()
        grants = self.store.list_permission_grants(self.actor_id)
        if self.store.get_user(self.actor_id) is None or not any(
            grant.role == RoleName.ADMIN for grant in grants
        ):
            raise ForbiddenError("You do not have permission to perform this action.")

    def _check_assignment(self, role: RoleName | None, farm_ids: list[int]) -> None:
        problem = None
        if role is None:
            problem = ("body.role", "Choose a role.")
        elif role == RoleName.ADMIN and farm_ids:
            problem = ("body.farm_ids", "An admin has no farms.")
        elif role == RoleName.OPERATOR and len(farm_ids) != 1:
            problem = ("body.farm_ids", "An operator has exactly one farm.")
        elif role == RoleName.MANAGER and not farm_ids:
            problem = ("body.farm_ids", "A manager has at least one farm.")
        elif set(farm_ids) - self.store.active_farm_ids(farm_ids):
            problem = ("body.farm_ids", "Farm does not exist.")
        if problem:
            field, message = problem
            raise UnprocessableError(
                "The role and farm assignment is invalid.",
                [{"field": field, "message": message}],
            )

    def _hash(self, data: UserCreate | UserRestore) -> str:
        return self.hasher.hash(data.password.get_secret_value())

    def _existing(self, user_id: int) -> Any:
        user = self.store.get_user(user_id)
        if user is None:
            raise _not_found(user_id)
        return user

    def _save(
        self, user: Any, role: RoleName, farm_ids: list[int], now: int
    ) -> UserRead:
        self.store.set_assignments(user.id, role, farm_ids, now)
        self.store.commit()
        return self._read(user)

    def _read(self, user: Any) -> UserRead:
        return _to_read(user, self.store.list_permission_grants(user.id))


def _to_read(user: Any, grants: tuple) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=grants[0].role if grants else None,
        farm_ids=sorted(g.farm_id for g in grants if g.farm_id is not None),
        is_deleted=user.is_deleted,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _not_found(user_id: int) -> NotFoundError:
    return NotFoundError(f"User {user_id} does not exist.")
