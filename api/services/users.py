from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from typing import Any, Protocol

from pwdlib import PasswordHash

from api.authorization_types import PermissionGrant
from api.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnprocessableError,
)
from api.schemas.pagination import Page, PaginationParams
from api.schemas.users import (
    PermissionAssignment,
    PermissionRead,
    UserCreate,
    UserRead,
    UserUpdate,
)
from api.services.clock import now_epoch
from api.services.passwords import password_hash
from api.services.user_permissions import validate_permissions

ADMIN_GRANT = PermissionGrant("admin", None)


class UserStore(Protocol):
    def list_users(
        self,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[Any], int]: ...

    def get_user(self, user_id: int) -> Any | None: ...

    def list_permission_grants(
        self,
        user_id: int,
    ) -> tuple[PermissionGrant, ...]: ...

    def list_permission_grants_for_users(
        self,
        user_ids: Sequence[int],
    ) -> dict[int, tuple[PermissionGrant, ...]]: ...

    def transaction(self) -> AbstractContextManager[None]: ...

    def email_exists(self, email: str) -> bool: ...

    def get_active_farm_ids(
        self,
        farm_ids: Collection[int],
    ) -> set[int]: ...

    def get_role_ids(
        self,
        role_names: Collection[str],
    ) -> dict[str, int]: ...

    def lock_admin_role(self) -> bool: ...

    def get_user_for_update(self, user_id: int) -> Any | None: ...

    def get_user_by_email_for_update(self, email: str) -> Any | None: ...

    def reactivate_user(
        self,
        user: Any,
        *,
        full_name: str,
        password_hash: str,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> None: ...

    def has_other_admin(self, user_id: int) -> bool: ...

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        password_hash: str,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> Any: ...

    def replace_permissions(
        self,
        user: Any,
        assignments: Sequence[tuple[int, int | None]],
        now: int,
    ) -> None: ...

    def deactivate_user(
        self,
        user: Any,
        now: int,
    ) -> None: ...


def user_to_read(
    user: Any,
    grants: Sequence[PermissionGrant],
) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        permissions=[PermissionRead.model_validate(grant) for grant in grants],
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


class UserService:
    def __init__(
        self,
        store: UserStore,
        clock: Callable[[], int] = now_epoch,
        hasher: PasswordHash = password_hash,
    ) -> None:
        self.store = store
        self.clock = clock
        self.hasher = hasher

    def list_users(self, params: PaginationParams) -> Page[UserRead]:
        users, total = self.store.list_users(
            limit=params.limit,
            offset=params.offset,
        )

        grants = self.store.list_permission_grants_for_users(
            [user.id for user in users]
        )

        return Page[UserRead](
            items=[user_to_read(user, grants.get(user.id, ())) for user in users],
            total=total,
            limit=params.limit,
            offset=params.offset,
        )

    def get_user(self, user_id: int) -> UserRead:
        user = self.store.get_user(user_id)

        if user is None:
            raise NotFoundError(f"User {user_id} does not exist.")

        grants = self.store.list_permission_grants(user_id)

        return user_to_read(user, grants)

    def create_user(
        self,
        data: UserCreate,
        *,
        actor_id: int,
    ) -> UserRead:
        with self.store.transaction():
            self._ensure_admin(actor_id)

            if self.store.email_exists(data.email):
                raise ConflictError("Email address is already in use.")

            grants, assignments = self._validate_assignments(data.permissions)

            hashed_password = self.hasher.hash(data.password.get_secret_value())

            user = self.store.create_user(
                email=data.email,
                full_name=data.full_name,
                password_hash=hashed_password,
                assignments=assignments,
                now=self.clock(),
            )

            result = user_to_read(user, grants)

        return result

    def reactivate_user(
        self,
        data: UserCreate,
        *,
        actor_id: int,
    ) -> UserRead:
        with self.store.transaction():
            self._ensure_admin(actor_id)

            user = self.store.get_user_by_email_for_update(data.email)

            if user is None:
                raise NotFoundError("User does not exist.")

            if not user.is_deleted:
                raise ConflictError("User account is already active.")

            grants, assignments = self._validate_assignments(data.permissions)

            hashed_password = self.hasher.hash(data.password.get_secret_value())

            self.store.reactivate_user(
                user,
                full_name=data.full_name,
                password_hash=hashed_password,
                assignments=assignments,
                now=self.clock(),
            )

            result = user_to_read(user, grants)

        return result

    def update_user(
        self,
        user_id: int,
        data: UserUpdate,
        *,
        actor_id: int,
    ) -> UserRead:
        with self.store.transaction():
            self._ensure_admin(actor_id)

            user = self.store.get_user_for_update(user_id)

            if user is None:
                raise NotFoundError(f"User {user_id} does not exist.")

            grants, assignments = self._validate_assignments(data.permissions)

            self._ensure_admin_remains(user_id, grants)

            self.store.replace_permissions(
                user,
                assignments,
                self.clock(),
            )

            result = user_to_read(user, grants)

        return result

    def deactivate_user(
        self,
        user_id: int,
        *,
        actor_id: int,
    ) -> None:
        with self.store.transaction():
            self._ensure_admin(actor_id)

            user = self.store.get_user_for_update(user_id)

            if user is None:
                raise NotFoundError(f"User {user_id} does not exist.")

            self._ensure_admin_remains(user_id, ())

            self.store.deactivate_user(user, self.clock())

    def _validate_assignments(
        self,
        permissions: Sequence[PermissionAssignment],
    ) -> tuple[list[PermissionGrant], list[tuple[int, int | None]]]:
        grants = [
            PermissionGrant(
                role=permission.role,
                farm_id=permission.farm_id,
            )
            for permission in permissions
        ]

        try:
            validate_permissions(grants)
        except ValueError as error:
            raise UnprocessableError(str(error)) from error

        farm_ids = {grant.farm_id for grant in grants if grant.farm_id is not None}

        role_names = {grant.role for grant in grants}

        if self.store.get_active_farm_ids(farm_ids) != farm_ids:
            raise UnprocessableError("One or more farms do not exist.")

        role_ids = self.store.get_role_ids(role_names)

        if set(role_ids) != role_names:
            raise UnprocessableError("One or more roles do not exist.")

        assignments = [(role_ids[grant.role], grant.farm_id) for grant in grants]

        return grants, assignments

    def _ensure_admin(self, actor_id: int) -> None:
        if not self.store.lock_admin_role():
            raise ForbiddenError("Access denied.")

        if self.store.get_user(actor_id) is None:
            raise UnauthorizedError("The user is no longer active.")

        grants = self.store.list_permission_grants(actor_id)

        if ADMIN_GRANT not in grants:
            raise ForbiddenError("Access denied.")

    def _ensure_admin_remains(
        self,
        user_id: int,
        new_grants: Sequence[PermissionGrant],
    ) -> None:
        if ADMIN_GRANT in new_grants:
            return

        current_grants = self.store.list_permission_grants(user_id)

        if ADMIN_GRANT in current_grants and not self.store.has_other_admin(user_id):
            raise ConflictError(
                "The system must have at least one active administrator."
            )
