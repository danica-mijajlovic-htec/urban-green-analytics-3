from unittest.mock import Mock

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.data_access.auth import AuthRepository
from api.data_access.user_seed import UserSeedRepository
from api.models import Farm, Role, User, UserPermission


@pytest.fixture
def session():
    return Mock(spec=Session)


def test_acquire_seed_lock(session):
    repository = UserSeedRepository(session)

    repository.acquire_seed_lock()

    statement, params = session.execute.call_args.args

    assert "pg_advisory_xact_lock" in str(statement)
    assert params == {"namespace": 0x55474133, "operation": 1}


def test_get_existing_emails_includes_deleted_users(session):
    session.scalars.return_value.all.return_value = [
        "admin@example.com",
        "deleted@example.com",
    ]

    repository = UserSeedRepository(session)

    assert repository.get_existing_emails() == {
        "admin@example.com",
        "deleted@example.com",
    }

    statement = session.scalars.call_args.args[0]

    assert statement.compare(select(User.email))
    assert statement.get_execution_options()["include_deleted"] is True


def test_get_roles(session):
    session.execute.return_value = [
        ("admin", 1),
        ("operator", 2),
    ]

    repository = UserSeedRepository(session)

    assert repository.get_roles() == {"admin": 1, "operator": 2}

    statement = session.execute.call_args.args[0]

    assert statement.compare(select(Role.name, Role.id))
    assert not statement.get_execution_options().get("include_deleted")


def test_get_farms(session):
    session.execute.return_value = [
        ("Farm A", 10),
        ("Farm B", 20),
    ]

    repository = UserSeedRepository(session)

    assert repository.get_farms() == [
        ("Farm A", 10),
        ("Farm B", 20),
    ]

    statement = session.execute.call_args.args[0]

    assert statement.compare(select(Farm.name, Farm.id))
    assert not statement.get_execution_options().get("include_deleted")


def test_create_user(session):
    def assign_generated_id():
        user = session.add.call_args.args[0]
        user.id = 101

    session.flush.side_effect = assign_generated_id

    repository = UserSeedRepository(session)

    user_id = repository.create_user(
        email="admin@example.com",
        full_name="Test Admin",
        password_hash="test-hash",
        timestamp=1234,
    )

    user = session.add.call_args.args[0]

    assert isinstance(user, User)
    assert user_id == 101
    assert user.email == "admin@example.com"
    assert user.full_name == "Test Admin"
    assert user.password_hash == "test-hash"
    assert user.created_at == user.updated_at == 1234

    session.flush.assert_called_once_with()


def test_create_permission(session):
    repository = UserSeedRepository(session)

    repository.create_permission(
        user_id=101,
        role_id=2,
        farm_id=10,
        timestamp=1234,
    )

    permission = session.add.call_args.args[0]

    assert isinstance(permission, UserPermission)
    assert permission.user_id == 101
    assert permission.role_id == 2
    assert permission.farm_id == 10
    assert permission.created_at == permission.updated_at == 1234


@pytest.mark.parametrize(
    "method, value, column",
    [
        ("get_by_email", "admin@example.com", User.email),
        ("get_by_id", 101, User.id),
    ],
)
def test_auth_repository_lookup(session, method, value, column):
    user = Mock(spec=User)
    session.scalar.return_value = user

    repository = AuthRepository(session)

    assert getattr(repository, method)(value) is user

    statement = session.scalar.call_args.args[0]

    assert statement.compare(select(User).where(column == value))
    assert not statement.get_execution_options().get("include_deleted")

    session.scalar.return_value = None

    assert getattr(repository, method)(value) is None
