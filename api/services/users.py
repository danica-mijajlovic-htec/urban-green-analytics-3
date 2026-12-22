from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

from api.authorization_types import PermissionGrant
from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.pagination import Page, PaginationParams
from api.schemas.users import (
    Assignments,
    RoleAssignmentRead,
    UserCreate,
    UserRead,
)
from api.services.assignments import Role, assignments_problem, farm_problem
from api.services.clock import now_epoch
from api.services.passwords import password_hash


class UserStore(Protocol):
    def find_user_including_deleted(self, email: str) -> Any | None: ...

    def get_user(self, user_id: int) -> Any | None: ...

    def list_users(self, *, limit: int, offset: int) -> tuple[list[Any], int]: ...

    def list_permission_grants(self, user_id: int) -> tuple[PermissionGrant, ...]: ...

    def grants_by_user(
        self, user_ids: Sequence[int]
    ) -> dict[int, tuple[PermissionGrant, ...]]: ...

    def existing_farm_ids(self, farm_ids: Sequence[int]) -> set[int]: ...

    def lock_active_admins(self) -> set[int]:
        """Active admin IDs , locked until the transaction ends."""

    def add_user(
        self,
        values: dict[str, Any],
        assignments: Mapping[str, Sequence[int]],
        now: int,
    ) -> Any | None:
        """Create user and assignments, or None if email exists."""

    def restore_user(
        self,
        user_id: int,
        values: dict[str, Any],
        assignments: Mapping[str, Sequence[int]],
        now: int,
    ) -> Any: ...

    def replace_assignments(
        self, user_id: int, assignments: Mapping[str, Sequence[int]], now: int
    ) -> None: ...

    def deactivate_user(self, user_id: int, now: int) -> None:
        """Mark the user and their assignments as deleted."""


def user_to_read(user: Any, grants: Sequence[PermissionGrant]) -> UserRead:
    # The client's view of a user. The password hash is never copied.
    farms_by_role: dict[str, list[int]] = {}
    for grant in grants:
        farm_ids = farms_by_role.setdefault(grant.role, [])
        if grant.farm_id is not None:
            farm_ids.append(grant.farm_id)
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        assignments=[
            RoleAssignmentRead(role=role, farm_ids=sorted(farm_ids))
            for role, farm_ids in farms_by_role.items()
        ],
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class UserService:
    def __init__(self, store: UserStore, clock: Callable[[], int] = now_epoch) -> None:
        self.store = store
        self.clock = clock

    def list_users(self, params: PaginationParams) -> Page[UserRead]:
        users, total = self.store.list_users(limit=params.limit, offset=params.offset)
        grants = self.store.grants_by_user([user.id for user in users])
        return Page[UserRead](
            items=[user_to_read(user, grants.get(user.id, ())) for user in users],
            total=total,
            limit=params.limit,
            offset=params.offset,
        )

    def get_user(self, user_id: int) -> UserRead:
        user = self._existing_user(user_id)
        return user_to_read(user, self.store.list_permission_grants(user_id))

    def create_user(self, data: UserCreate) -> UserRead:
        assignments = self._checked_assignments(data)
        existing = self.store.find_user_including_deleted(data.email)
        if existing is not None and not existing.is_deleted:
            raise _email_taken(data.email)
        values = {
            "full_name": data.full_name,
            "password_hash": password_hash.hash(data.password),
        }
        now = self.clock()
        if existing is None:
            user = self.store.add_user(
                {**values, "email": data.email}, assignments, now
            )
            if user is None:
                raise _email_taken(data.email)
        else:
            # Returning users get their old account, not a second one.
            user = self.store.restore_user(existing.id, values, assignments, now)
        return user_to_read(user, self.store.list_permission_grants(user.id))

    def change_assignments(self, user_id: int, data: Assignments) -> UserRead:
        self._existing_user(user_id)
        assignments = self._checked_assignments(data)
        if Role.ADMIN not in assignments:
            self._ensure_an_admin_remains(user_id)
        self.store.replace_assignments(user_id, assignments, self.clock())
        return self.get_user(user_id)

    def deactivate_user(self, user_id: int) -> None:
        self._existing_user(user_id)
        self._ensure_an_admin_remains(user_id)
        self.store.deactivate_user(user_id, self.clock())

    def _existing_user(self, user_id: int) -> Any:
        user = self.store.get_user(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} does not exist.")
        return user

    def _checked_assignments(self, data: Assignments) -> dict[str, list[int]]:
        checked: dict[str, list[int]] = {}
        for assignment in data.assignments:
            role = assignment.role.value
            if role in checked:
                raise _invalid_assignments("Each role can be listed only once.")
            farm_ids = sorted(set(assignment.farm_ids))
            problem = farm_problem(role, len(farm_ids))
            if problem:
                raise _invalid_assignments(problem)
            checked[role] = farm_ids
        problem = assignments_problem(checked)
        if problem:
            raise _invalid_assignments(problem)
        wanted = sorted({farm_id for ids in checked.values() for farm_id in ids})
        missing = set(wanted) - self.store.existing_farm_ids(wanted)
        if missing:
            raise UnprocessableError(
                "Some referenced farms do not exist.",
                [
                    {
                        "field": "body.assignments",
                        "message": f"Farm {farm_id} does not exist.",
                    }
                    for farm_id in sorted(missing)
                ],
            )
        return checked

    def _ensure_an_admin_remains(self, user_id: int) -> None:
        # Refuse a change that would leave no active admin.
        if self.store.lock_active_admins() == {user_id}:
            raise ConflictError("At least one active admin must remain.")


def _email_taken(email: str) -> ConflictError:
    return ConflictError(
        f"The email '{email}' is already used by another user.",
        [{"field": "body.email", "message": "Email already in use."}],
    )


def _invalid_assignments(message: str) -> UnprocessableError:
    return UnprocessableError(
        message, [{"field": "body.assignments", "message": message}]
    )
