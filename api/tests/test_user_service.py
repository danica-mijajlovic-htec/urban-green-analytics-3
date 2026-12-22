import pytest
from pydantic import ValidationError

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.users import (
    Grant,
    GrantsUpdate,
    UserCreate,
    UserFilters,
    UserReactivate,
)
from api.services.passwords import password_hash
from api.services.users import UserService, _grant_problems
from api.tests.fake_user_admin_store import FakeUserAdminStore

NOW = 1_800_000_000
ADMIN_ID = 1
ANA_ID = 2
OLD_ID = 3


@pytest.fixture
def store():
    store = FakeUserAdminStore(farm_ids={1, 2, 3})
    store.add("admin@example.com", [("admin", None)])
    store.add("ana@example.com", [("manager", 1), ("operator", 2)])
    store.add("old@example.com", [], is_deleted=True)
    return store


@pytest.fixture
def service(store):
    return UserService(store, clock=lambda: NOW, current_user_id=ADMIN_ID)


def new_user(**changes):
    data = {
        "email": "New.User@Example.com",
        "full_name": "New User",
        "password": "a-long-password",
        "grants": [{"role": "operator", "farm_id": 3}],
    }
    return UserCreate(**{**data, **changes})


def grants(*pairs):
    return GrantsUpdate(grants=[{"role": r, "farm_id": f} for r, f in pairs])


def roles(user):
    return [(grant.role, grant.farm_id) for grant in user.grants]


def comeback(*pairs, password="a-new-long-password"):
    return UserReactivate(
        password=password,
        grants=[{"role": r, "farm_id": f} for r, f in pairs],
    )


# The rules for roles and farms.


@pytest.mark.parametrize(
    "pairs",
    [
        [("admin", None)],
        [("manager", 1), ("manager", 2)],
        [("manager", 1), ("operator", 2)],
    ],
)
def test_valid_roles_and_farms_pass(pairs):
    assert _grant_problems([Grant(role=r, farm_id=f) for r, f in pairs]) == []


@pytest.mark.parametrize(
    ("pairs", "problem"),
    [
        ([("admin", None), ("manager", 1)], "An admin has a single grant"),
        ([("admin", 1)], "An admin has a single grant"),
        ([("manager", None)], "Every role except admin needs a farm"),
        ([("manager", 1), ("operator", 1)], "only one role per farm"),
        ([("operator", 1), ("operator", 2)], "an operator on only one farm"),
    ],
)
def test_invalid_roles_and_farms_are_refused(pairs, problem):
    problems = _grant_problems([Grant(role=r, farm_id=f) for r, f in pairs])

    assert len(problems) == 1
    assert problem in problems[0]


def test_a_farm_that_does_not_exist_is_refused(service):
    with pytest.raises(UnprocessableError):
        service.replace_grants(ANA_ID, grants(("manager", 9)))


def test_a_role_missing_from_the_database_is_refused(service, store):
    store.role_ids = lambda: {"admin": 1, "manager": 2}

    with pytest.raises(UnprocessableError):
        service.replace_grants(ANA_ID, grants(("operator", 1)))


# Creating users.


def test_creates_a_user_with_a_hashed_password(service, store):
    user = service.create_user(new_user())

    assert user.email == "new.user@example.com"
    assert roles(user) == [("operator", 3)]
    stored = store.users[user.id]
    assert password_hash.verify("a-long-password", stored.password_hash)
    assert "password" not in user.model_dump_json()


def test_the_service_hashes_with_the_seed_hasher(store):
    service = UserService(store, current_user_id=ADMIN_ID)

    assert service.hasher is password_hash


def test_a_password_with_outer_spaces_is_refused():
    with pytest.raises(ValidationError):
        new_user(password=" a-long-password ")


def test_an_email_in_use_is_refused(service):
    with pytest.raises(ConflictError, match="another account"):
        service.create_user(new_user(email="ANA@example.com"))


def test_a_deactivated_users_email_points_to_reactivating(service):
    with pytest.raises(ConflictError, match="reactivate"):
        service.create_user(new_user(email="old@example.com"))


# Listing and viewing users.


def test_lists_active_or_deactivated_users(service):
    active = service.list_users(UserFilters())
    deactivated = service.list_users(UserFilters(deactivated=True))

    assert [user.id for user in active.items] == [ADMIN_ID, ANA_ID]
    assert active.total == 2
    assert [user.id for user in deactivated.items] == [OLD_ID]


def test_gets_a_user_with_their_roles(service):
    user = service.get_user(ANA_ID)

    assert roles(user) == [("manager", 1), ("operator", 2)]


def test_a_missing_user_is_not_found(service):
    with pytest.raises(NotFoundError):
        service.get_user(99)


# Changing roles and farms.


def test_replaces_roles_and_farms(service):
    user = service.replace_grants(ANA_ID, grants(("manager", 3)))

    assert roles(user) == [("manager", 3)]
    assert user.updated_at == NOW


def test_an_admin_cannot_change_their_own_roles(service):
    with pytest.raises(ConflictError, match="your own roles"):
        service.replace_grants(ADMIN_ID, grants(("manager", 1)))


def test_a_deactivated_users_roles_cannot_change(service):
    with pytest.raises(ConflictError, match="Reactivate"):
        service.replace_grants(OLD_ID, grants(("manager", 1)))


# Deactivating and reactivating.


def test_deactivating_removes_the_roles_too(service):
    service.deactivate_user(ANA_ID)

    user = service.get_user(ANA_ID)
    assert user.is_deleted is True
    assert user.grants == []


def test_deactivating_twice_changes_nothing(service, store):
    service.deactivate_user(OLD_ID)

    assert store.users[OLD_ID].updated_at == 0


def test_an_admin_cannot_deactivate_themselves(service):
    with pytest.raises(ConflictError, match="your own account"):
        service.deactivate_user(ADMIN_ID)


def test_reactivates_with_a_new_password_and_new_roles(service, store):
    user = service.reactivate_user(OLD_ID, comeback(("operator", 1)))

    assert user.is_deleted is False
    assert roles(user) == [("operator", 1)]
    stored = store.users[OLD_ID]
    assert password_hash.verify("a-new-long-password", stored.password_hash)


def test_an_active_user_cannot_be_reactivated(service):
    with pytest.raises(ConflictError, match="already active"):
        service.reactivate_user(ANA_ID, comeback(("operator", 1)))


# Keeping at least one admin.


def test_another_admin_can_be_deactivated(service, store):
    other = store.add("other.admin@example.com", [("admin", None)])

    service.deactivate_user(other.id)

    assert store.users[other.id].is_deleted is True


def test_the_last_admin_cannot_be_deactivated(service, store):
    other = store.add("other.admin@example.com", [("admin", None)])
    store.deactivate_user(store.users[ADMIN_ID], now=0)  # done by the other

    with pytest.raises(ConflictError, match="last admin"):
        service.deactivate_user(other.id)


def test_the_last_admin_keeps_the_admin_role(service, store):
    other = store.add("other.admin@example.com", [("admin", None)])
    store.deactivate_user(store.users[ADMIN_ID], now=0)  # done by the other

    with pytest.raises(ConflictError, match="last admin"):
        service.replace_grants(other.id, grants(("manager", 1)))
