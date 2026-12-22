import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.data_access.users import UserRepository
from api.models import (
    Base,
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Role,
    User,
    UserPermission,
)
from api.services.authorization import (
    Action,
    AuthorizationContext,
    PermissionGrant,
    Resource,
)

TIMES = {"created_at": 1000, "updated_at": 1000}


def user(user_id):
    return User(
        id=user_id,
        email=f"user{user_id}@example.com",
        full_name=f"User {user_id}",
        password_hash="unused-in-repository-tests",
        is_deleted=False,
        **TIMES,
    )


def role(role_id, name, is_deleted=False):
    return Role(
        id=role_id,
        name=name,
        description=name,
        is_deleted=is_deleted,
        **TIMES,
    )


def farm(farm_id, is_deleted=False):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=is_deleted,
        **TIMES,
    )


def permission(user_id, role_id, farm_id, is_deleted=False):
    return UserPermission(
        user_id=user_id,
        role_id=role_id,
        farm_id=farm_id,
        is_deleted=is_deleted,
        **TIMES,
    )


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            session.add_all(
                [
                    City(
                        id=1,
                        name="Berlin",
                        region="Berlin",
                        country="Germany",
                        **TIMES,
                    ),
                    InfrastructureType(
                        id=1,
                        name="Greenhouse",
                        description="Greenhouse",
                        **TIMES,
                    ),
                    GrowingSystemType(
                        id=1,
                        name="Hydroponics",
                        description="Hydroponics",
                        **TIMES,
                    ),
                    role(1, "admin"),
                    role(2, "manager"),
                    role(3, "operator"),
                    role(4, "deleted_role", is_deleted=True),
                    user(1),
                    user(2),
                    user(3),
                    user(4),
                ]
            )

            session.flush()

            session.add_all(
                [
                    farm(1),
                    farm(2),
                    farm(3),
                    farm(4, is_deleted=True),
                ]
            )

            session.flush()

            session.add_all(
                [
                    permission(1, 1, None),
                    permission(2, 2, 1),
                    permission(2, 2, 3),
                    permission(2, 2, 4),
                    permission(3, 3, 2),
                    permission(2, 2, 2, is_deleted=True),
                    permission(2, 4, 2),
                ]
            )

            session.commit()

            yield UserRepository(session)

    finally:
        engine.dispose()


def test_admin_permission_has_no_farm(repository):
    grants = repository.list_permission_grants(1)

    assert grants == (PermissionGrant("admin", None),)


def test_manager_receives_only_active_assignments(repository):
    grants = repository.list_permission_grants(2)

    assert set(grants) == {
        PermissionGrant("manager", 1),
        PermissionGrant("manager", 3),
        PermissionGrant("manager", 4),
    }


def test_operator_receives_only_their_farm(repository):
    grants = repository.list_permission_grants(3)

    assert grants == (PermissionGrant("operator", 2),)


@pytest.mark.parametrize("user_id", [4, 999])
def test_missing_permissions_return_empty_tuple(repository, user_id):
    assert repository.list_permission_grants(user_id) == ()


def test_permissions_produce_the_correct_farm_scope(repository):
    context = AuthorizationContext(grants=repository.list_permission_grants(2))

    scope = context.scope_for(
        Resource.HARVESTS,
        Action.READ,
    )

    assert scope == frozenset({1, 3, 4})


@pytest.mark.parametrize(
    "email",
    [
        "User10@example.com",
        " user10@example.com ",
    ],
)
def test_non_normalized_email_is_rejected(repository, email):
    new_user = user(10)
    new_user.email = email

    with pytest.raises(IntegrityError), repository.session.begin_nested():
        repository.session.add(new_user)
        repository.session.flush()


def test_deleted_user_email_remains_reserved(repository):
    existing_user = repository.get_user(1)
    existing_user.is_deleted = True
    repository.session.flush()

    new_user = user(10)
    new_user.email = existing_user.email

    with pytest.raises(IntegrityError), repository.session.begin_nested():
        repository.session.add(new_user)
        repository.session.flush()


def test_list_users_applies_pagination(repository):
    users, total = repository.list_users(limit=2, offset=1)

    assert [user.id for user in users] == [2, 3]
    assert total == 4


def test_list_users_excludes_deleted_users(repository):
    deleted_user = repository.get_user(2)
    deleted_user.is_deleted = True
    repository.session.flush()

    users, total = repository.list_users(limit=10, offset=0)

    assert [user.id for user in users] == [1, 3, 4]
    assert total == 3


def test_list_users_returns_empty_page(repository):
    users, total = repository.list_users(limit=10, offset=100)

    assert users == []
    assert total == 4


def test_email_exists_for_active_user(repository):
    assert repository.email_exists("user1@example.com")


def test_email_exists_for_deleted_user(repository):
    deleted_user = repository.get_user(1)
    deleted_user.is_deleted = True
    repository.session.flush()

    assert repository.email_exists("user1@example.com")
    assert repository.find_user_by_email("user1@example.com") is None


def test_email_does_not_exist(repository):
    assert not repository.email_exists("unknown@example.com")


def test_list_permission_grants_for_multiple_users(repository):
    grants = repository.list_permission_grants_for_users([1, 2, 3])

    assert grants[1] == (PermissionGrant("admin", None),)

    assert set(grants[2]) == {
        PermissionGrant("manager", 1),
        PermissionGrant("manager", 3),
        PermissionGrant("manager", 4),
    }

    assert grants[3] == (PermissionGrant("operator", 2),)


def test_list_permission_grants_excludes_unrequested_users(repository):
    grants = repository.list_permission_grants_for_users([1])

    assert set(grants) == {1}


def test_list_permission_grants_for_empty_user_ids(repository):
    assert repository.list_permission_grants_for_users([]) == {}


def test_list_permission_grants_for_users_without_assignments(repository):
    assert repository.list_permission_grants_for_users([4, 999]) == {}


def test_get_active_farm_ids(repository):
    farm_ids = repository.get_active_farm_ids({1, 2, 4, 999})

    assert farm_ids == {1, 2}


def test_get_active_farm_ids_with_empty_input(repository):
    assert repository.get_active_farm_ids(set()) == set()


def test_get_role_ids(repository):
    role_ids = repository.get_role_ids(
        {"admin", "manager", "operator", "deleted_role", "unknown"}
    )

    assert role_ids == {
        "admin": 1,
        "manager": 2,
        "operator": 3,
    }


def test_get_role_ids_with_empty_input(repository):
    assert repository.get_role_ids(set()) == {}


def test_create_user_with_multiple_roles(repository):
    created = repository.create_user(
        email="new@example.com",
        full_name="New User",
        password_hash="example-hash",
        assignments=[(2, 1), (3, 2)],
        now=2000,
    )
    created_id = created.id
    repository.session.commit()

    stored = repository.get_user(created_id)

    assert stored.email == "new@example.com"
    assert stored.full_name == "New User"
    assert stored.password_hash == "example-hash"
    assert stored.created_at == 2000
    assert stored.updated_at == 2000
    assert stored.is_deleted is False

    assert set(repository.list_permission_grants(created_id)) == {
        PermissionGrant("manager", 1),
        PermissionGrant("operator", 2),
    }


def test_create_admin_without_farm(repository):
    created = repository.create_user(
        email="admin@example.com",
        full_name="New Admin",
        password_hash="example-hash",
        assignments=[(1, None)],
        now=2000,
    )

    assert repository.list_permission_grants(created.id) == (
        PermissionGrant("admin", None),
    )


def test_create_user_can_be_rolled_back(repository):
    created = repository.create_user(
        email="rollback@example.com",
        full_name="Rollback User",
        password_hash="example-hash",
        assignments=[(2, 1)],
        now=2000,
    )
    created_id = created.id

    repository.session.rollback()

    assert repository.get_user(created_id) is None
    assert repository.list_permission_grants(created_id) == ()


def test_replace_permissions(repository):
    target = repository.get_user(2)

    repository.replace_permissions(
        target,
        assignments=[(2, 1), (3, 2)],
        now=2000,
    )
    repository.session.commit()

    assert set(repository.list_permission_grants(2)) == {
        PermissionGrant("manager", 1),
        PermissionGrant("operator", 2),
    }

    permissions = repository.session.scalars(
        select(UserPermission)
        .where(UserPermission.user_id == 2)
        .execution_options(include_deleted=True)
    ).all()

    removed = [permission for permission in permissions if permission.farm_id in {3, 4}]

    assert len(removed) == 2
    assert all(permission.is_deleted for permission in removed)
    assert all(permission.updated_at == 2000 for permission in removed)
    assert target.updated_at == 2000


def test_replace_permissions_without_changes(repository):
    target = repository.get_user(3)

    repository.replace_permissions(
        target,
        assignments=[(3, 2)],
        now=2000,
    )

    permissions = repository.session.scalars(
        select(UserPermission)
        .where(UserPermission.user_id == 3)
        .execution_options(include_deleted=True)
    ).all()

    assert len(permissions) == 1
    assert permissions[0].is_deleted is False
    assert permissions[0].updated_at == 1000
    assert target.updated_at == 1000


def test_deactivate_user(repository):
    target = repository.get_user(2)

    repository.deactivate_user(target, now=2000)
    repository.session.commit()

    assert target.is_deleted is True
    assert target.updated_at == 2000
    assert repository.get_user(2) is None
    assert repository.email_exists("user2@example.com")
    assert repository.list_permission_grants(2) == ()


def test_no_other_active_admin(repository):
    assert repository.has_other_admin(1) is False


def test_other_active_admin_exists(repository):
    repository.create_user(
        email="admin2@example.com",
        full_name="Second Admin",
        password_hash="example-hash",
        assignments=[(1, None)],
        now=2000,
    )

    assert repository.has_other_admin(1) is True


def test_deleted_admin_does_not_count(repository):
    second_admin = repository.create_user(
        email="admin2@example.com",
        full_name="Second Admin",
        password_hash="example-hash",
        assignments=[(1, None)],
        now=2000,
    )

    repository.deactivate_user(second_admin, now=3000)
    repository.session.flush()

    assert repository.has_other_admin(1) is False


def test_admin_without_active_admin_grant_does_not_count(repository):
    second_admin = repository.create_user(
        email="admin2@example.com",
        full_name="Second Admin",
        password_hash="example-hash",
        assignments=[(1, None)],
        now=2000,
    )

    repository.replace_permissions(
        second_admin,
        assignments=[(2, 1)],
        now=3000,
    )

    assert repository.has_other_admin(1) is False


def test_get_user_for_update(repository):
    assert repository.get_user_for_update(1).id == 1
    assert repository.get_user_for_update(999) is None


def test_lock_admin_role(repository):
    assert repository.lock_admin_role() is True


def test_transaction_commits_changes(repository):
    with repository.transaction():
        created = repository.create_user(
            email="transaction@example.com",
            full_name="Transaction User",
            password_hash="example-hash",
            assignments=[(2, 1)],
            now=2000,
        )
        created_id = created.id

    repository.session.rollback()

    assert repository.get_user(created_id) is not None
    assert repository.list_permission_grants(created_id) == (
        PermissionGrant("manager", 1),
    )


def test_transaction_rolls_back_on_error(repository):
    with pytest.raises(RuntimeError), repository.transaction():
        created = repository.create_user(
            email="transaction@example.com",
            full_name="Transaction User",
            password_hash="example-hash",
            assignments=[(2, 1)],
            now=2000,
        )
        created_id = created.id

        raise RuntimeError("Simulated failure")

    assert repository.get_user(created_id) is None
    assert repository.list_permission_grants(created_id) == ()


def test_get_user_by_email_for_update_finds_active_user(repository):
    row = repository.get_user_by_email_for_update("user2@example.com")

    assert row is not None
    assert row.id == 2
    assert row.is_deleted is False


def test_get_user_by_email_for_update_finds_deleted_user(repository):
    with repository.transaction():
        row = repository.get_user_for_update(2)
        repository.deactivate_user(row, 2000)

    assert repository.get_user(2) is None

    row = repository.get_user_by_email_for_update("user2@example.com")

    assert row is not None
    assert row.id == 2
    assert row.is_deleted is True


def test_get_user_by_email_for_update_returns_none_for_unknown_email(repository):
    assert repository.get_user_by_email_for_update("missing@example.com") is None


def test_reactivate_user_preserves_identity_and_replaces_permissions(repository):
    with repository.transaction():
        row = repository.get_user_for_update(2)
        original_created_at = row.created_at

        repository.deactivate_user(row, 2000)

    with repository.transaction():
        row = repository.get_user_by_email_for_update("user2@example.com")

        repository.reactivate_user(
            row,
            full_name="Returning User",
            password_hash="new-password-hash",
            assignments=[(3, 2)],
            now=3000,
        )

    row = repository.get_user(2)

    assert row is not None
    assert row.id == 2
    assert row.email == "user2@example.com"
    assert row.full_name == "Returning User"
    assert row.password_hash == "new-password-hash"
    assert row.created_at == original_created_at
    assert row.updated_at == 3000
    assert row.is_deleted is False

    assert repository.list_permission_grants(2) == (PermissionGrant("operator", 2),)
