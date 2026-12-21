import pytest

from api.exceptions import ConflictError, NotFoundError, UnprocessableError
from api.schemas.pagination import PaginationParams
from api.schemas.users import Assignments, UserCreate
from api.services.passwords import password_hash
from api.services.users import UserService
from api.tests.fake_user_store import FakeUserStore

NOW = 5000
PASSWORD = "a-long-enough-password"


@pytest.fixture
def store():
    return FakeUserStore()


@pytest.fixture
def service(store):
    return UserService(store, clock=lambda: NOW)


def only(role, *farm_ids):
    return [{"role": role, "farm_ids": list(farm_ids)}]


def new_user(**changes):
    values = {
        "email": "new@example.com",
        "full_name": "New User",
        "password": PASSWORD,
        "assignments": only("operator", 1),
    }
    return UserCreate(**{**values, **changes})


def step_down(service, user_id):
    service.change_assignments(user_id, Assignments(assignments=only("operator", 1)))


def deactivate(service, user_id):
    service.deactivate_user(user_id)


def test_create_user_returns_exactly_the_public_fields(service):
    created = service.create_user(new_user(assignments=only("manager", 3, 1, 3)))

    assert created.model_dump() == {
        "id": 3,
        "email": "new@example.com",
        "full_name": "New User",
        "assignments": [{"role": "manager", "farm_ids": [1, 3]}],
        "created_at": NOW,
        "updated_at": NOW,
    }


def test_a_user_can_hold_different_roles_on_different_farms(service):
    two_roles = only("manager", 1, 3) + only("operator", 2)

    created = service.create_user(new_user(assignments=two_roles))

    assert created.model_dump()["assignments"] == two_roles
    assert service.get_user(created.id).model_dump()["assignments"] == two_roles


def test_the_same_farm_listed_twice_counts_once(service):
    created = service.create_user(new_user(assignments=only("operator", 1, 1)))

    assert created.assignments[0].farm_ids == [1]


def test_create_user_with_a_taken_email_is_refused(service):
    with pytest.raises(ConflictError):
        service.create_user(new_user(email="max@example.com"))


def test_create_user_loses_a_race_for_the_email_and_is_refused(service, store):
    store.add_user = lambda values, assignments, now: None

    with pytest.raises(ConflictError):
        service.create_user(new_user())


def test_create_user_with_a_deactivated_email_restores_the_old_account(service, store):
    service.deactivate_user(2)

    restored = service.create_user(
        new_user(
            email="max@example.com",
            full_name="Max Again",
            assignments=only("operator", 2),
        )
    )

    assert restored.id == 2
    assert restored.full_name == "Max Again"
    assert restored.model_dump()["assignments"] == only("operator", 2)
    assert password_hash.verify(PASSWORD, store.users[2].password_hash)


def test_create_user_with_the_wrong_number_of_farms_is_refused(service):
    with pytest.raises(UnprocessableError) as error:
        service.create_user(new_user(assignments=only("operator")))

    assert error.value.details == [
        {
            "field": "body.assignments",
            "message": "An operator needs exactly one farm.",
        }
    ]


def test_create_user_with_unknown_farms_is_refused(service):
    with pytest.raises(UnprocessableError) as error:
        service.create_user(new_user(assignments=only("manager", 1, 16, 9)))

    assert error.value.details == [
        {"field": "body.assignments", "message": "Farm 9 does not exist."},
        {"field": "body.assignments", "message": "Farm 16 does not exist."},
    ]


def test_a_role_can_be_listed_only_once(service):
    twice = only("manager", 1) + only("manager", 2)

    with pytest.raises(UnprocessableError) as error:
        service.create_user(new_user(assignments=twice))

    assert error.value.message == "Each role can be listed only once."


def test_change_assignments_replaces_all_roles_and_farms(service):
    two_roles = only("manager", 2, 3) + only("operator", 1)

    changed = service.change_assignments(2, Assignments(assignments=two_roles))

    assert changed.model_dump()["assignments"] == two_roles
    assert changed.updated_at == NOW


def test_change_assignments_checks_the_farm_rule(service):
    with pytest.raises(UnprocessableError) as error:
        service.change_assignments(2, Assignments(assignments=only("admin", 1)))

    assert error.value.details == [
        {"field": "body.assignments", "message": "An admin has no farms."}
    ]


@pytest.mark.parametrize(
    "action",
    [
        lambda service: service.get_user(99),
        lambda service: service.change_assignments(
            99, Assignments(assignments=only("admin"))
        ),
        lambda service: service.deactivate_user(99),
    ],
)
def test_an_unknown_user_is_not_found(service, action):
    with pytest.raises(NotFoundError):
        action(service)


@pytest.mark.parametrize("remove_admin", [step_down, deactivate])
def test_the_last_admin_cannot_be_removed(service, store, remove_admin):
    with pytest.raises(ConflictError):
        remove_admin(service, 1)

    assert store.lock_active_admins() == {1}


@pytest.mark.parametrize("remove_admin", [step_down, deactivate])
def test_an_admin_can_be_removed_while_another_admin_remains(
    service, store, remove_admin
):
    service.change_assignments(2, Assignments(assignments=only("admin")))

    remove_admin(service, 1)

    assert store.lock_active_admins() == {2}


@pytest.mark.parametrize(
    ("assignments", "message"),
    [
        (only("admin") + only("operator", 1), "An admin cannot have another role."),
        (
            only("manager", 1, 2) + only("operator", 2),
            "A farm can be listed under only one role.",
        ),
    ],
)
def test_roles_that_do_not_fit_together_are_refused(service, assignments, message):
    with pytest.raises(UnprocessableError) as error:
        service.create_user(new_user(assignments=assignments))

    assert error.value.details == [{"field": "body.assignments", "message": message}]


def test_list_users_returns_a_page_with_roles_and_farms(service):
    service.create_user(new_user(assignments=only("manager", 2, 3)))

    page = service.list_users(PaginationParams(limit=2, offset=1))

    assert page.model_dump(exclude={"items"}) == {"total": 3, "limit": 2, "offset": 1}
    assert [(user.id, user.model_dump()["assignments"]) for user in page.items] == [
        (2, []),
        (3, only("manager", 2, 3)),
    ]
