import pytest
from sqlalchemy import create_engine, event, select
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
NOW = 2000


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


def new_user(repository, email="new@example.com", assignments=None):
    values = {"email": email, "full_name": "New User", "password_hash": "hash"}
    return repository.add_user(values, assignments or {"operator": [1]}, NOW)


def test_add_user_stores_the_user_with_all_their_assignments(repository):
    created = new_user(repository, assignments={"manager": [1, 3], "operator": [2]})

    assert repository.find_user_by_email("new@example.com").id == created.id
    assert created.created_at == NOW
    assert set(repository.list_permission_grants(created.id)) == {
        PermissionGrant("manager", 1),
        PermissionGrant("manager", 3),
        PermissionGrant("operator", 2),
    }


def test_add_admin_stores_one_assignment_without_a_farm(repository):
    created = new_user(repository, assignments={"admin": []})

    assert repository.list_permission_grants(created.id) == (
        PermissionGrant("admin", None),
    )


def test_add_user_with_a_taken_email_writes_nothing_and_keeps_working(repository):
    assert new_user(repository, email="user1@example.com") is None

    assert repository.list_users(limit=10, offset=0)[1] == 4
    assert new_user(repository) is not None


def test_list_users_pages_through_the_active_users(repository):
    repository.deactivate_user(2, NOW)

    users, total = repository.list_users(limit=1, offset=1)

    assert [u.id for u in users] == [3]
    assert total == 3


def test_grants_by_user_answers_for_many_users_at_once(repository):
    grants = repository.grants_by_user([1, 3, 4])

    assert grants == {
        1: (PermissionGrant("admin", None),),
        3: (PermissionGrant("operator", 2),),
    }


def test_grants_by_user_runs_one_query_however_many_users(repository):
    queries = []
    engine = repository.session.get_bind()
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args))

    repository.grants_by_user([1, 2, 3, 4])

    assert len(queries) == 1


def test_existing_farm_ids_ignores_missing_and_deleted_farms(repository):
    assert repository.existing_farm_ids([1, 2, 4, 99]) == {1, 2}


def test_replace_assignments_marks_the_old_ones_deleted(repository):
    repository.replace_assignments(3, {"manager": [1, 3], "operator": [2]}, NOW)

    assert set(repository.list_permission_grants(3)) == {
        PermissionGrant("manager", 1),
        PermissionGrant("manager", 3),
        PermissionGrant("operator", 2),
    }
    old = repository.session.scalar(
        select(UserPermission)
        .where(
            UserPermission.user_id == 3,
            UserPermission.role_id == 3,
            UserPermission.created_at == 1000,
        )
        .execution_options(include_deleted=True)
    )
    assert old.is_deleted is True
    assert old.updated_at == NOW
    assert repository.get_user(3).updated_at == NOW
    assert repository.list_permission_grants(1) == (PermissionGrant("admin", None),)


def test_deactivate_user_hides_the_user_and_deletes_their_assignments(repository):
    repository.deactivate_user(3, NOW)

    assert repository.get_user(3) is None
    assert repository.find_user_by_email("user3@example.com") is None
    assert repository.list_permission_grants(3) == ()
    kept = repository.find_user_including_deleted("user3@example.com")
    assert kept.is_deleted is True
    assert kept.updated_at == NOW


def test_restore_user_brings_back_the_same_account_with_new_details(repository):
    repository.deactivate_user(3, NOW)

    values = {"full_name": "Back Again", "password_hash": "new-hash"}
    repository.restore_user(3, values, {"manager": [1]}, NOW + 1)

    restored = repository.get_user(3)
    assert restored.full_name == "Back Again"
    assert restored.password_hash == "new-hash"
    assert restored.updated_at == NOW + 1
    assert repository.list_permission_grants(3) == (PermissionGrant("manager", 1),)


def test_lock_active_admins_lists_only_active_admins(repository):
    demoted = new_user(repository, email="a2@example.com", assignments={"admin": []})
    deactivated = new_user(
        repository, email="a3@example.com", assignments={"admin": []}
    )
    assert repository.lock_active_admins() == {1, demoted.id, deactivated.id}

    repository.replace_assignments(demoted.id, {"operator": [1]}, NOW)
    repository.deactivate_user(deactivated.id, NOW)

    assert repository.lock_active_admins() == {1}


def test_existing_farm_ids_of_no_farms_is_empty(repository):
    assert repository.existing_farm_ids([]) == set()
