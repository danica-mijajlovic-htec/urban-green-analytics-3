import pytest

from api.authorization import Action, Permission, Principal, Resource, Role
from api.exceptions import ForbiddenError

ALL, OWN, NO = "all", "own", "none"
R = Resource

# (read, write) per resource, written out from the ticket's table.
EXPECTED = {
    Role.ADMIN: {r: (ALL, ALL) for r in Resource},
    Role.MANAGER: {
        R.FARM: (OWN, NO),
        R.SENSOR: (OWN, NO),
        R.SENSOR_TYPE: (ALL, NO),
        R.CROP: (ALL, NO),
        R.HARVEST: (OWN, NO),
        R.REFERENCE: (ALL, NO),
    },
    Role.OPERATOR: {
        R.FARM: (OWN, NO),
        R.SENSOR: (NO, NO),
        R.SENSOR_TYPE: (NO, NO),
        R.CROP: (ALL, NO),
        R.HARVEST: (OWN, OWN),
        R.REFERENCE: (ALL, NO),
    },
}


def cells():
    for role, resources in EXPECTED.items():
        for resource, (read, write) in resources.items():
            for action in Action:
                expected = read if action is Action.READ else write
                yield pytest.param(
                    role, resource, action, expected,
                    id=f"{role}-{resource}-{action}",
                )  # fmt: skip


def principal(*permissions: tuple[str, int | None]) -> Principal:
    return Principal(1, tuple(Permission(r, f) for r, f in permissions))


@pytest.mark.parametrize(("role", "resource", "action", "expected"), list(cells()))
def test_every_cell_of_the_matrix(role, resource, action, expected):
    user = principal((role, None if role is Role.ADMIN else 1))

    if expected == NO:
        with pytest.raises(ForbiddenError):
            user.require(resource, action)
        return
    access = user.require(resource, action)
    assert access.farm_ids == (None if expected == ALL else frozenset({1}))


def test_a_manager_of_several_farms_gets_all_of_them():
    user = principal(("manager", 1), ("manager", 2))

    access = user.require(Resource.HARVEST, Action.READ)

    assert access.farm_ids == {1, 2}
    assert access.allows_farm(2)
    assert not access.allows_farm(3)


def test_roles_add_up_per_action():
    user = principal(("manager", 1), ("operator", 2))

    assert user.require(Resource.HARVEST, Action.READ).farm_ids == {1, 2}
    assert user.require(Resource.HARVEST, Action.UPDATE).farm_ids == {2}
    assert user.require(Resource.SENSOR, Action.READ).farm_ids == {1}


def test_a_user_without_permissions_may_do_nothing():
    user = principal()

    for resource in Resource:
        for action in Action:
            with pytest.raises(ForbiddenError):
                user.require(resource, action)


def test_an_unknown_role_grants_nothing():
    with pytest.raises(ForbiddenError):
        principal(("boss", 1)).require(Resource.HARVEST, Action.READ)


def test_a_farm_role_without_a_farm_grants_nothing():
    with pytest.raises(ForbiddenError):
        principal(("manager", None)).require(Resource.HARVEST, Action.READ)


def test_an_admin_row_with_a_farm_grants_nothing():
    with pytest.raises(ForbiddenError):
        principal(("admin", 1)).require(Resource.FARM, Action.DELETE)


def test_an_invalid_admin_row_does_not_override_a_farm_scope():
    user = principal(("admin", 1), ("manager", 2))

    access = user.require(Resource.HARVEST, Action.READ)

    assert access.farm_ids == {2}
    assert not access.is_unrestricted
    assert access.allows_farm(2)
    assert not access.allows_farm(1)
