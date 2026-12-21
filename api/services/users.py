from collections.abc import Callable, Iterable
from typing import Any, Protocol

from api.authorization_types import PermissionGrant
from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.pagination import Page
from api.schemas.users import (
    Assignment,
    AssignmentRead,
    UserCreate,
    UserFilters,
    UserReactivate,
    UserRead,
    UserUpdate,
)
from api.services.clock import now_epoch
from api.services.passwords import password_hash

ADMIN = "admin"
ROLE_ORDER = ("admin", "manager", "operator")

Grants = tuple[PermissionGrant, ...]


class UserStore(Protocol):
    def list_users(
        self, *, limit: int, offset: int, deactivated: bool
    ) -> tuple[list[Any], int]: ...

    def get_user(self, user_id: int) -> Any | None: ...

    def get_user_any_state(self, user_id: int) -> Any | None: ...

    def find_user_by_email_any_state(self, email: str) -> Any | None: ...

    def list_permission_grants(self, user_id: int) -> Grants: ...

    def list_permission_grants_for_users(
        self, user_ids: list[int]
    ) -> dict[int, Grants]: ...

    def existing_farm_ids(self, farm_ids: set[int]) -> set[int]: ...

    def lock_active_admins(self) -> set[int]: ...

    def add_user(self, values: dict[str, Any], grants: Grants) -> Any: ...

    def update_user(
        self, user_id: int, values: dict[str, Any], grants: Grants | None, now: int
    ) -> Any | None: ...

    def deactivate_user(self, user_id: int, now: int) -> None: ...

    def reactivate_user(
        self, user_id: int, password_hash: str, grants: Grants, now: int
    ) -> Any | None: ...


class UserService:
    def __init__(self, store: UserStore, clock: Callable[[], int] = now_epoch) -> None:
        self.store = store
        self.clock = clock

    def list_users(self, filters: UserFilters) -> Page[UserRead]:
        users, total = self.store.list_users(
            limit=filters.limit,
            offset=filters.offset,
            deactivated=filters.deactivated,
        )
        grants = self.store.list_permission_grants_for_users([u.id for u in users])
        return Page[UserRead](
            items=[self._to_read(user, grants[user.id]) for user in users],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_user(self, user_id: int) -> UserRead:
        user = self.store.get_user(user_id)
        if user is None:
            raise _not_found(user_id)
        return self._to_read(user)

    def create_user(self, data: UserCreate) -> UserRead:
        self._ensure_email_is_free(data.email)
        grants = _to_grants(data.assignments)
        self._ensure_farms_exist(grants)
        now = self.clock()
        user = self.store.add_user(
            {
                "email": data.email,
                "full_name": data.full_name,
                "password_hash": password_hash.hash(data.password),
                "created_at": now,
                "updated_at": now,
            },
            grants,
        )
        return self._to_read(user)

    def update_user(self, user_id: int, data: UserUpdate) -> UserRead:
        if self.store.get_user(user_id) is None:
            raise _not_found(user_id)
        values = data.model_dump(exclude_unset=True, exclude={"assignments"})
        grants = None
        if data.assignments is not None:
            grants = _to_grants(data.assignments)
            self._ensure_farms_exist(grants)
            if not _has_admin(grants):
                self._ensure_not_last_admin(user_id)
        now = self.clock()
        values["updated_at"] = now
        user = self.store.update_user(user_id, values, grants, now)
        if user is None:
            raise _not_found(user_id)
        return self._to_read(user)

    def deactivate_user(self, user_id: int) -> None:
        if self.store.get_user(user_id) is None:
            raise _not_found(user_id)
        self._ensure_not_last_admin(user_id)
        self.store.deactivate_user(user_id, self.clock())

    def reactivate_user(self, user_id: int, data: UserReactivate) -> UserRead:
        user = self.store.get_user_any_state(user_id)
        if user is None:
            raise _not_found(user_id)
        if not user.is_deleted:
            raise ConflictError(f"User {user_id} is already active.")
        grants = _to_grants(data.assignments)
        self._ensure_farms_exist(grants)
        user = self.store.reactivate_user(
            user_id, password_hash.hash(data.password), grants, self.clock()
        )
        if user is None:
            raise _not_found(user_id)
        return self._to_read(user)

    def _to_read(self, user: Any, grants: Grants | None = None) -> UserRead:
        if grants is None:
            grants = self.store.list_permission_grants(user.id)
        farms: dict[str, list[int]] = {}
        for grant in grants:
            role_farms = farms.setdefault(grant.role, [])
            if grant.farm_id is not None:
                role_farms.append(grant.farm_id)
        assignments = [
            AssignmentRead(role=role, farm_ids=sorted(farms[role]))
            for role in ROLE_ORDER
            if role in farms
        ]
        return UserRead(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            assignments=assignments,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def _ensure_email_is_free(self, email: str) -> None:
        existing = self.store.find_user_by_email_any_state(email)
        if existing is None:
            return
        if existing.is_deleted:
            message = (
                f"The email '{email}' belongs to deactivated user "
                f"{existing.id}. Reactivate that user instead."
            )
        else:
            message = f"The email '{email}' is already used by another user."
        raise ConflictError(
            message, [{"field": "body.email", "message": "Email already in use."}]
        )

    def _ensure_farms_exist(self, grants: Grants) -> None:
        wanted = {grant.farm_id for grant in grants if grant.farm_id is not None}
        missing = wanted - self.store.existing_farm_ids(wanted)
        if missing:
            ids = ", ".join(str(farm_id) for farm_id in sorted(missing))
            raise UnprocessableError(
                f"Farms {ids} do not exist.",
                [{"field": "body.assignments", "message": "Unknown farm id."}],
            )

    def _ensure_not_last_admin(self, user_id: int) -> None:
        if self.store.lock_active_admins() == {user_id}:
            raise ConflictError(f"User {user_id} is the last active admin.")


def _to_grants(assignments: Iterable[Assignment]) -> Grants:
    """Turn role groups into one grant per role and farm."""
    grants: list[PermissionGrant] = []
    for assignment in assignments:
        if not assignment.farm_ids:
            grants.append(PermissionGrant(role=assignment.role, farm_id=None))
        for farm_id in assignment.farm_ids:
            grants.append(PermissionGrant(role=assignment.role, farm_id=farm_id))
    return tuple(grants)


def _has_admin(grants: Grants) -> bool:
    return any(grant.role == ADMIN for grant in grants)


def _not_found(user_id: int) -> NotFoundError:
    return NotFoundError(f"User {user_id} does not exist.")
