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
    FarmAssignment,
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

        self._check_assignments(data.assignments)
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
        return self._save(user, data.assignments, now)

    def update_user(self, user_id: int, data: UserUpdate) -> UserRead:
        self._start_change()
        user = self._existing(user_id)
        current = self._read(user)
        assignments = (
            current.assignments if data.assignments is None else data.assignments
        )

        if user_id == self.actor_id and _roles(assignments) != _roles(
            current.assignments
        ):
            raise ConflictError("You cannot change your own role.")

        self._check_assignments(assignments)
        now = self.clock()
        user.updated_at = now
        return self._save(user, assignments, now)

    def deactivate_user(self, user_id: int) -> None:
        self._start_change()
        if user_id == self.actor_id:
            raise ConflictError("You cannot deactivate your own account.")
        user = self._existing(user_id)
        now = self.clock()
        user.is_deleted = True
        user.updated_at = now
        self.store.set_assignments(user_id, [], now)
        self.store.commit()

    def restore_user(self, user_id: int, data: UserRestore) -> UserRead:
        self._start_change()
        user = self.store.get_user(user_id, include_deleted=True)
        if user is None:
            raise _not_found(user_id)
        if not user.is_deleted:
            raise ConflictError("The account is already active.")

        self._check_assignments(data.assignments)
        now = self.clock()
        user.is_deleted = False
        user.updated_at = now
        user.password_hash = self._hash(data)
        return self._save(user, data.assignments, now)

    def _start_change(self) -> None:
        """Lock, then check that the caller is still an admin."""
        self.store.lock_user_changes()
        grants = self.store.list_permission_grants(self.actor_id)
        if self.store.get_user(self.actor_id) is None or not any(
            grant.role == RoleName.ADMIN for grant in grants
        ):
            raise ForbiddenError("You do not have permission to perform this action.")

    def _check_assignments(self, assignments: list[FarmAssignment]) -> None:
        problem = None

        if not assignments:
            problem = ("body.assignments", "At least one assignment is required.")

        admin_assignments = [
            assignment
            for assignment in assignments
            if assignment.role == RoleName.ADMIN
        ]

        if problem is None and admin_assignments:
            if len(assignments) != 1 or admin_assignments[0].farm_id is not None:
                problem = (
                    "body.assignments",
                    "An admin must be the only assignment and have no farm.",
                )

        non_admin = [
            assignment
            for assignment in assignments
            if assignment.role != RoleName.ADMIN
        ]

        if problem is None and any(
            assignment.farm_id is None for assignment in non_admin
        ):
            problem = (
                "body.assignments",
                "Manager and operator assignments require a farm.",
            )

        farm_ids = [
            assignment.farm_id
            for assignment in non_admin
            if assignment.farm_id is not None
        ]

        if problem is None and len(farm_ids) != len(set(farm_ids)):
            problem = (
                "body.assignments",
                "A farm can have only one role per user.",
            )

        operator_assignments = [
            assignment
            for assignment in assignments
            if assignment.role == RoleName.OPERATOR
        ]

        if problem is None and len(operator_assignments) > 1:
            problem = (
                "body.assignments",
                "An operator can be assigned to exactly one farm.",
            )

        if problem is None and farm_ids:
            active_farm_ids = self.store.active_farm_ids(farm_ids)
            if set(farm_ids) - active_farm_ids:
                problem = (
                    "body.assignments",
                    "Farm does not exist or is inactive.",
                )

        if problem:
            field, message = problem
            raise UnprocessableError(
                "The user assignments are invalid.",
                [{"field": field, "message": message}],
            )

    def _hash(self, data: UserCreate | UserRestore) -> str:
        return self.hasher.hash(data.password.get_secret_value())

    def _existing(self, user_id: int) -> Any:
        user = self.store.get_user(user_id)
        if user is None:
            raise _not_found(user_id)
        return user

    def _save(self, user: Any, assignments: list[FarmAssignment], now: int) -> UserRead:
        self.store.set_assignments(
            user.id,
            [(assignment.role, assignment.farm_id) for assignment in assignments],
            now,
        )
        self.store.commit()
        return self._read(user)

    def _read(self, user: Any) -> UserRead:
        return _to_read(user, self.store.list_permission_grants(user.id))


def _roles(assignments: list[FarmAssignment]) -> set[RoleName]:
    return {assignment.role for assignment in assignments}


def _to_read(user: Any, grants: tuple) -> UserRead:
    assignments = [
        FarmAssignment(role=grant.role, farm_id=grant.farm_id) for grant in grants
    ]
    assignments.sort(
        key=lambda assignment: (
            assignment.farm_id is not None,
            assignment.farm_id or 0,
            assignment.role.value,
        )
    )
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        assignments=assignments,
        is_deleted=user.is_deleted,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _not_found(user_id: int) -> NotFoundError:
    return NotFoundError(f"User {user_id} does not exist.")
