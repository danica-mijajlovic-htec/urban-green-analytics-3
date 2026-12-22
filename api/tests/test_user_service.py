from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from api.authorization_types import PermissionGrant
from api.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnprocessableError,
)
from api.schemas.pagination import PaginationParams
from api.schemas.users import UserCreate, UserUpdate
from api.services.passwords import password_hash
from api.services.users import UserService, UserStore


@pytest.fixture
def store():
    return Mock(spec=UserStore)


def make_user(user_id: int):
    return SimpleNamespace(
        id=user_id,
        email=f"user{user_id}@example.com",
        full_name=f"User {user_id}",
        password_hash="sensitive-hash",
        created_at=1000,
        updated_at=1000,
    )


@pytest.fixture
def admin_store(store):
    store.transaction.return_value = nullcontext()
    store.lock_admin_role.return_value = True
    store.get_user.return_value = make_user(1)
    store.list_permission_grants.return_value = (PermissionGrant("admin", None),)
    store.email_exists.return_value = False
    store.get_active_farm_ids.return_value = {1, 2}
    store.get_role_ids.return_value = {
        "manager": 2,
        "operator": 3,
    }
    store.create_user.return_value = make_user(10)

    return store


@pytest.fixture
def create_data():
    return UserCreate(
        email="User10@Example.com",
        full_name="User 10",
        password="GreenAnalytics2026!",
        permissions=[
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 2},
        ],
    )


@pytest.fixture
def update_data():
    return UserUpdate(
        permissions=[
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 2},
        ]
    )


# Read operations


def test_list_users_loads_permissions_in_bulk(store):
    store.list_users.return_value = (
        [make_user(1), make_user(2)],
        10,
    )

    store.list_permission_grants_for_users.return_value = {
        1: (PermissionGrant("admin", None),),
        2: (PermissionGrant("manager", 1),),
    }

    result = UserService(store).list_users(PaginationParams(limit=2, offset=0))

    assert result.total == 10
    assert result.limit == 2
    assert len(result.items) == 2
    assert result.items[0].permissions[0].role == "admin"
    assert result.items[1].permissions[0].farm_id == 1

    store.list_users.assert_called_once_with(limit=2, offset=0)
    store.list_permission_grants_for_users.assert_called_once_with([1, 2])
    store.list_permission_grants.assert_not_called()


def test_get_user_returns_safe_response(store):
    store.get_user.return_value = make_user(1)
    store.list_permission_grants.return_value = (PermissionGrant("admin", None),)

    result = UserService(store).get_user(1)

    assert result.id == 1
    assert result.email == "user1@example.com"
    assert result.permissions[0].role == "admin"
    assert "password" not in result.model_dump()
    assert "password_hash" not in result.model_dump()


def test_get_unknown_user_raises_not_found(store):
    store.get_user.return_value = None

    with pytest.raises(NotFoundError):
        UserService(store).get_user(999)

    store.list_permission_grants.assert_not_called()


# User creation


def test_create_user(admin_store, create_data):
    service = UserService(admin_store, clock=lambda: 2000)

    result = service.create_user(create_data, actor_id=1)

    values = admin_store.create_user.call_args.kwargs

    assert values["email"] == "user10@example.com"
    assert values["full_name"] == "User 10"
    assert values["assignments"] == [(2, 1), (3, 2)]
    assert values["now"] == 2000

    hashed = values["password_hash"]

    assert hashed.startswith("$argon2id$")
    assert password_hash.verify(
        create_data.password.get_secret_value(),
        hashed,
    )

    assert result.id == 10
    assert "password" not in result.model_dump()
    assert "password_hash" not in result.model_dump()

    admin_store.transaction.assert_called_once()
    admin_store.lock_admin_role.assert_called_once()


def test_create_user_rejects_existing_email(admin_store, create_data):
    admin_store.email_exists.return_value = True

    with pytest.raises(ConflictError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


def test_create_user_rejects_duplicate_farm(admin_store, create_data):
    create_data.permissions[1].farm_id = 1

    with pytest.raises(UnprocessableError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


def test_create_user_rejects_missing_farm(admin_store, create_data):
    admin_store.get_active_farm_ids.return_value = {1}

    with pytest.raises(UnprocessableError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


def test_create_user_rejects_missing_role(admin_store, create_data):
    admin_store.get_role_ids.return_value = {"manager": 2}

    with pytest.raises(UnprocessableError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


@pytest.mark.parametrize("role", ["manager", "operator"])
def test_non_admin_cannot_create_user(admin_store, create_data, role):
    admin_store.list_permission_grants.return_value = (PermissionGrant(role, 1),)

    with pytest.raises(ForbiddenError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


def test_deleted_admin_cannot_create_user(admin_store, create_data):
    admin_store.get_user.return_value = None

    with pytest.raises(UnauthorizedError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


def test_missing_admin_role_denies_creation(admin_store, create_data):
    admin_store.lock_admin_role.return_value = False

    with pytest.raises(ForbiddenError):
        UserService(admin_store).create_user(create_data, actor_id=1)

    admin_store.create_user.assert_not_called()


# Permission updates


def test_update_user(admin_store, update_data):
    target = make_user(2)
    admin_store.get_user_for_update.return_value = target

    admin_store.list_permission_grants.side_effect = lambda user_id: (
        (PermissionGrant("admin", None),)
        if user_id == 1
        else (PermissionGrant("manager", 3),)
    )

    result = UserService(admin_store, clock=lambda: 2000).update_user(
        2, update_data, actor_id=1
    )

    assert result.id == 2
    assert result.permissions[0].role == "manager"
    assert result.permissions[1].role == "operator"

    admin_store.replace_permissions.assert_called_once_with(
        target, [(2, 1), (3, 2)], 2000
    )
    admin_store.has_other_admin.assert_not_called()


@pytest.mark.parametrize("other_admin_exists", [True, False])
def test_admin_changes_own_role(
    admin_store,
    update_data,
    other_admin_exists,
):
    target = make_user(1)
    admin_store.get_user_for_update.return_value = target
    admin_store.has_other_admin.return_value = other_admin_exists

    service = UserService(admin_store, clock=lambda: 2000)

    if other_admin_exists:
        result = service.update_user(1, update_data, actor_id=1)

        assert result.id == 1
        admin_store.replace_permissions.assert_called_once()
    else:
        with pytest.raises(ConflictError):
            service.update_user(1, update_data, actor_id=1)

        admin_store.replace_permissions.assert_not_called()

    admin_store.has_other_admin.assert_called_once_with(1)


def test_last_admin_can_keep_admin_role(admin_store):
    admin_store.get_user_for_update.return_value = make_user(1)
    admin_store.get_active_farm_ids.return_value = set()
    admin_store.get_role_ids.return_value = {"admin": 1}
    admin_store.has_other_admin.return_value = False

    data = UserUpdate(permissions=[{"role": "admin", "farm_id": None}])

    result = UserService(admin_store).update_user(1, data, actor_id=1)

    assert result.permissions[0].role == "admin"
    admin_store.has_other_admin.assert_not_called()


def test_update_unknown_user(admin_store, update_data):
    admin_store.get_user_for_update.return_value = None

    with pytest.raises(NotFoundError):
        UserService(admin_store).update_user(999, update_data, actor_id=1)

    admin_store.replace_permissions.assert_not_called()


def test_update_rejects_duplicate_farm(admin_store, update_data):
    admin_store.get_user_for_update.return_value = make_user(2)
    update_data.permissions[1].farm_id = 1

    with pytest.raises(UnprocessableError):
        UserService(admin_store).update_user(2, update_data, actor_id=1)

    admin_store.replace_permissions.assert_not_called()


# User deactivation


def test_deactivate_user(admin_store):
    target = make_user(2)
    admin_store.get_user_for_update.return_value = target

    admin_store.list_permission_grants.side_effect = lambda user_id: (
        (PermissionGrant("admin", None),)
        if user_id == 1
        else (PermissionGrant("operator", 1),)
    )

    UserService(admin_store, clock=lambda: 2000).deactivate_user(2, actor_id=1)

    admin_store.deactivate_user.assert_called_once_with(target, 2000)
    admin_store.has_other_admin.assert_not_called()


@pytest.mark.parametrize("other_admin_exists", [True, False])
def test_admin_deactivates_self(admin_store, other_admin_exists):
    target = make_user(1)
    admin_store.get_user_for_update.return_value = target
    admin_store.has_other_admin.return_value = other_admin_exists

    service = UserService(admin_store, clock=lambda: 2000)

    if other_admin_exists:
        service.deactivate_user(1, actor_id=1)

        admin_store.deactivate_user.assert_called_once_with(target, 2000)
    else:
        with pytest.raises(ConflictError):
            service.deactivate_user(1, actor_id=1)

        admin_store.deactivate_user.assert_not_called()

    admin_store.has_other_admin.assert_called_once_with(1)


def test_deactivate_unknown_user(admin_store):
    admin_store.get_user_for_update.return_value = None

    with pytest.raises(NotFoundError):
        UserService(admin_store).deactivate_user(999, actor_id=1)

    admin_store.deactivate_user.assert_not_called()


# Authorization


@pytest.mark.parametrize("role", ["manager", "operator"])
def test_non_admin_cannot_update_or_deactivate(
    admin_store,
    update_data,
    role,
):
    admin_store.list_permission_grants.return_value = (PermissionGrant(role, 1),)

    service = UserService(admin_store)

    with pytest.raises(ForbiddenError):
        service.update_user(2, update_data, actor_id=1)

    with pytest.raises(ForbiddenError):
        service.deactivate_user(2, actor_id=1)

    admin_store.replace_permissions.assert_not_called()
    admin_store.deactivate_user.assert_not_called()


# User reactivation


def test_reactivate_user(admin_store, create_data):
    target = make_user(10)
    target.is_deleted = True

    admin_store.get_user_by_email_for_update.return_value = target

    service = UserService(admin_store, clock=lambda: 2000)

    result = service.reactivate_user(create_data, actor_id=1)

    admin_store.get_user_by_email_for_update.assert_called_once_with(create_data.email)

    args, values = admin_store.reactivate_user.call_args

    assert args == (target,)
    assert values["full_name"] == create_data.full_name
    assert values["assignments"] == [(2, 1), (3, 2)]
    assert values["now"] == 2000

    hashed = values["password_hash"]

    assert hashed.startswith("$argon2id$")
    assert password_hash.verify(
        create_data.password.get_secret_value(),
        hashed,
    )

    assert result.id == 10
    assert "password" not in result.model_dump()
    assert "password_hash" not in result.model_dump()

    admin_store.transaction.assert_called_once()
    admin_store.lock_admin_role.assert_called_once()
    admin_store.create_user.assert_not_called()


def test_reactivate_unknown_user(admin_store, create_data):
    admin_store.get_user_by_email_for_update.return_value = None

    with pytest.raises(NotFoundError):
        UserService(admin_store).reactivate_user(create_data, actor_id=1)

    admin_store.reactivate_user.assert_not_called()


def test_reactivate_active_user_is_rejected(admin_store, create_data):
    target = make_user(10)
    target.is_deleted = False

    admin_store.get_user_by_email_for_update.return_value = target

    with pytest.raises(ConflictError):
        UserService(admin_store).reactivate_user(create_data, actor_id=1)

    admin_store.reactivate_user.assert_not_called()


def test_reactivate_rejects_invalid_assignments(admin_store, create_data):
    target = make_user(10)
    target.is_deleted = True

    admin_store.get_user_by_email_for_update.return_value = target

    create_data.permissions[1].farm_id = 1

    with pytest.raises(UnprocessableError):
        UserService(admin_store).reactivate_user(create_data, actor_id=1)

    admin_store.reactivate_user.assert_not_called()


@pytest.mark.parametrize("role", ["manager", "operator"])
def test_non_admin_cannot_reactivate_user(admin_store, create_data, role):
    admin_store.list_permission_grants.return_value = (PermissionGrant(role, 1),)

    with pytest.raises(ForbiddenError):
        UserService(admin_store).reactivate_user(create_data, actor_id=1)

    admin_store.get_user_by_email_for_update.assert_not_called()
    admin_store.reactivate_user.assert_not_called()
