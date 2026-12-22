import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from api.data_access.users import UserRepository
from api.exceptions import UnauthorizedError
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
from api.services.auth import AuthService
from api.services.authorization import (
    Action,
    AuthorizationContext,
    PermissionGrant,
    Resource,
)
from api.services.passwords import password_hash

TIMES = {"created_at": 1000, "updated_at": 1000}
SECRET = "test-secret-that-is-long-enough-for-hs256"
PASSWORD = "correct-horse"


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


def deactivate(repository, user_id):
    repository.session.get(User, user_id).is_deleted = True
    repository.session.commit()


def test_a_deactivated_user_is_not_found(repository):
    deactivate(repository, 3)

    assert repository.find_user_by_email("user3@example.com") is None
    assert repository.get_user(3) is None
    assert repository.get_user(1).email == "user1@example.com"


def test_a_deactivated_user_loses_login_and_token(repository):
    repository.session.get(User, 3).password_hash = password_hash.hash(PASSWORD)
    repository.session.commit()
    service = AuthService(repository, secret=SECRET, token_minutes=15)
    token = service.login("user3@example.com", PASSWORD).access_token
    assert service.current_user(token).id == 3

    deactivate(repository, 3)

    with pytest.raises(UnauthorizedError):
        service.current_user(token)
    with pytest.raises(UnauthorizedError):
        service.login("user3@example.com", PASSWORD)


# Managing users as an admin.


def test_role_ids_leave_out_deleted_roles(repository):
    assert repository.role_ids() == {"admin": 1, "manager": 2, "operator": 3}


def test_active_farm_ids_leave_out_missing_and_deleted_farms(repository):
    assert repository.active_farm_ids({1, 3, 4, 99}) == {1, 3}


def test_grants_by_user_loads_several_users_at_once(repository):
    assert repository.grants_by_user([1, 3, 4]) == {
        1: [PermissionGrant("admin", None)],
        3: [PermissionGrant("operator", 2)],
        4: [],
    }


def test_adds_a_user_with_their_grants(repository):
    values = {"email": "new@example.com", "full_name": "New", "password_hash": "-"}

    user = repository.add_user(values, [(3, 1)], now=2000)

    assert repository.find_user_by_email("new@example.com").id == user.id
    assert repository.list_permission_grants(user.id) == (
        PermissionGrant("operator", 1),
    )


def test_replacing_grants_marks_the_old_ones_deleted(repository):
    repository.replace_grants(repository.find_any_user(3), [(2, 1), (2, 3)], now=2000)

    assert set(repository.list_permission_grants(3)) == {
        PermissionGrant("manager", 1),
        PermissionGrant("manager", 3),
    }
    old = repository.session.scalars(
        select(UserPermission)
        .where(UserPermission.user_id == 3, UserPermission.role_id == 3)
        .execution_options(include_deleted=True)
    ).one()
    assert old.is_deleted is True
    assert old.updated_at == 2000


def test_deactivating_hides_the_user_and_their_grants(repository):
    repository.deactivate_user(repository.find_any_user(3), now=2000)

    assert repository.get_user(3) is None
    assert repository.find_any_user(3).is_deleted is True
    assert repository.list_permission_grants(3) == ()


def test_reactivating_gives_a_new_password_and_only_the_new_grants(repository):
    repository.deactivate_user(repository.find_any_user(3), now=2000)

    repository.reactivate_user(
        repository.find_any_user(3), [(2, 1)], "new-hash", now=3000
    )

    user = repository.get_user(3)
    assert user.updated_at == 3000
    assert user.password_hash == "new-hash"
    assert repository.list_permission_grants(3) == (PermissionGrant("manager", 1),)


def test_lists_active_or_deactivated_users(repository):
    repository.deactivate_user(repository.find_any_user(4), now=2000)

    active, total = repository.list_users(deactivated=False, limit=2, offset=0)
    deactivated, _ = repository.list_users(deactivated=True, limit=10, offset=0)

    assert [user.id for user in active] == [1, 2]
    assert total == 3
    assert [user.id for user in deactivated] == [4]


def test_finds_a_deactivated_user_by_email_only_as_admin(repository):
    repository.deactivate_user(repository.find_any_user(4), now=2000)

    assert repository.find_any_user_by_email("user4@example.com").id == 4
    assert repository.find_user_by_email("user4@example.com") is None


def test_lock_admin_ids_finds_active_admins_only(repository):
    assert repository.lock_admin_ids() == {1}

    repository.deactivate_user(repository.find_any_user(1), now=2000)

    assert repository.lock_admin_ids() == set()
