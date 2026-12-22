from collections.abc import Callable, Sequence
from typing import Any, Protocol

from pwdlib import PasswordHash

from api.authorization_types import PermissionGrant
from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.pagination import Page
from api.schemas.users import (
    Grant,
    GrantRead,
    GrantsUpdate,
    UserCreate,
    UserFilters,
    UserReactivate,
    UserRead,
)
from api.services.clock import now_epoch
from api.services.passwords import password_hash

# A role on a farm, as (role id, farm id).
# The farm is None for an admin.
RoleOnFarm = tuple[int, int | None]


class UserAdminStore(Protocol):
    def list_users(
        self, *, deactivated: bool, limit: int, offset: int
    ) -> tuple[list[Any], int]: ...

    def find_any_user(self, user_id: int) -> Any | None: ...

    def find_any_user_by_email(self, email: str) -> Any | None: ...

    def grants_by_user(
        self, user_ids: Sequence[int]
    ) -> dict[int, list[PermissionGrant]]: ...

    def role_ids(self) -> dict[str, int]: ...

    def active_farm_ids(self, farm_ids: set[int]) -> set[int]: ...

    def lock_admin_ids(self) -> set[int]: ...

    def add_user(
        self, values: dict[str, Any], grants: Sequence[RoleOnFarm], now: int
    ) -> Any: ...

    def replace_grants(
        self, user: Any, grants: Sequence[RoleOnFarm], now: int
    ) -> None: ...

    def deactivate_user(self, user: Any, now: int) -> None: ...

    def reactivate_user(
        self,
        user: Any,
        grants: Sequence[RoleOnFarm],
        password_hash: str,
        now: int,
    ) -> None: ...


class UserService:
    def __init__(
        self,
        store: UserAdminStore,
        clock: Callable[[], int] = now_epoch,
        *,
        current_user_id: int,
        hasher: PasswordHash = password_hash,
    ) -> None:
        self.store = store
        self.clock = clock
        self.current_user_id = current_user_id
        self.hasher = hasher

    def list_users(self, filters: UserFilters) -> Page[UserRead]:
        users, total = self.store.list_users(
            deactivated=filters.deactivated,
            limit=filters.limit,
            offset=filters.offset,
        )
        grants = self.store.grants_by_user([user.id for user in users])
        return Page[UserRead](
            items=[_to_read(user, grants[user.id]) for user in users],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )

    def get_user(self, user_id: int) -> UserRead:
        return self._read(self._find(user_id))

    def create_user(self, data: UserCreate) -> UserRead:
        grants = self._resolve_grants(data.grants)
        self._ensure_email_is_free(data.email)
        values = {
            "email": data.email,
            "full_name": data.full_name,
            "password_hash": self.hasher.hash(data.password),
        }
        user = self.store.add_user(values, grants, self.clock())
        return self._read(user)

    def replace_grants(self, user_id: int, data: GrantsUpdate) -> UserRead:
        user = self._find(user_id)
        self._ensure_not_self(user_id, "change your own roles")
        if user.is_deleted:
            raise ConflictError("The account is deactivated. Reactivate it.")
        grants = self._resolve_grants(data.grants)
        if not any(grant.role == "admin" for grant in data.grants):
            self._ensure_an_admin_remains(user_id)
        self.store.replace_grants(user, grants, self.clock())
        return self._read(user)

    def deactivate_user(self, user_id: int) -> None:
        user = self._find(user_id)
        self._ensure_not_self(user_id, "deactivate your own account")
        if user.is_deleted:
            return  # already deactivated, nothing to do
        self._ensure_an_admin_remains(user_id)
        self.store.deactivate_user(user, self.clock())

    def reactivate_user(self, user_id: int, data: UserReactivate) -> UserRead:
        user = self._find(user_id)
        if not user.is_deleted:
            raise ConflictError("The account is already active.")
        grants = self._resolve_grants(data.grants)
        password_hash = self.hasher.hash(data.password)
        self.store.reactivate_user(user, grants, password_hash, self.clock())
        return self._read(user)

    def _find(self, user_id: int) -> Any:
        user = self.store.find_any_user(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} does not exist.")
        return user

    def _read(self, user: Any) -> UserRead:
        return _to_read(user, self.store.grants_by_user([user.id])[user.id])

    def _ensure_not_self(self, user_id: int, action: str) -> None:
        # An admin can't lock themselves out by mistake.
        if user_id == self.current_user_id:
            raise ConflictError(f"You can't {action}. Ask another admin.")

    def _ensure_an_admin_remains(self, user_id: int) -> None:
        # Locks the admin grants until this change is saved, so two
        # admins removing each other at once can't both succeed.
        if self.store.lock_admin_ids() == {user_id}:
            raise ConflictError("This is the last admin. Make another admin first.")

    def _ensure_email_is_free(self, email: str) -> None:
        existing = self.store.find_any_user_by_email(email)
        if existing is None:
            return
        holder = (
            f"deactivated account {existing.id}; reactivate it instead"
            if existing.is_deleted
            else "another account"
        )
        raise ConflictError(
            f"The email '{email}' is already used by {holder}.",
            [{"field": "body.email", "message": "Email already in use."}],
        )

    def _resolve_grants(self, grants: Sequence[Grant]) -> list[RoleOnFarm]:
        """Check the roles and farms, then swap role names for ids."""
        problems = _grant_problems(grants)
        farm_ids = {grant.farm_id for grant in grants if grant.farm_id is not None}
        if farm_ids:
            missing = farm_ids - self.store.active_farm_ids(farm_ids)
            problems += [
                f"Farm {farm_id} does not exist." for farm_id in sorted(missing)
            ]
        role_ids = self.store.role_ids()
        unknown = {grant.role for grant in grants} - role_ids.keys()
        problems += [f"Role '{role}' does not exist." for role in sorted(unknown)]
        if problems:
            raise UnprocessableError(
                "The roles and farms are not valid.",
                [{"field": "body.grants", "message": problem} for problem in problems],
            )
        return [(role_ids[grant.role], grant.farm_id) for grant in grants]


def _grant_problems(grants: Sequence[Grant]) -> list[str]:
    """The rules for which roles and farms go together."""
    if any(grant.role == "admin" for grant in grants):
        if len(grants) > 1 or grants[0].farm_id is not None:
            return ["An admin has a single grant, with no farm."]
        return []
    problems = []
    farms = [grant.farm_id for grant in grants]
    if None in farms:
        problems.append("Every role except admin needs a farm.")
    known = [farm_id for farm_id in farms if farm_id is not None]
    if len(known) != len(set(known)):
        problems.append("A user can hold only one role per farm.")
    if sum(grant.role == "operator" for grant in grants) > 1:
        problems.append("A user can be an operator on only one farm.")
    return problems


def _to_read(user: Any, grants: Sequence[PermissionGrant]) -> UserRead:
    """The admin's view of a user. Never includes the password hash."""
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_deleted=user.is_deleted,
        grants=[GrantRead(role=g.role, farm_id=g.farm_id) for g in grants],
        created_at=user.created_at,
        updated_at=user.updated_at,
    )
