from types import SimpleNamespace

from api.services.access import Action, CurrentUser, Resource, Role, build_current_user

USER = SimpleNamespace(id=7, email="ana@example.com")
READ, WRITE = Action.READ, Action.WRITE


def build(*permissions):
    return build_current_user(USER, permissions)


def test_an_admin_permission_covers_every_farm():
    admin = build((None, "admin"))

    assert admin.is_admin
    assert admin.can(Resource.SENSORS, WRITE)
    assert admin.farms_for(Resource.HARVESTS, WRITE) is None


def test_a_user_with_farm_roles_is_not_an_admin():
    manager = build((1, "manager"), (2, "manager"))

    assert not manager.is_admin
    assert manager.farms_for(Resource.FARMS, READ) == {1, 2}
    assert manager.farms_for(Resource.FARMS, WRITE) == set()


def test_each_farm_uses_the_role_the_user_has_there():
    ana = build((1, "manager"), (2, "manager"), (3, "operator"))

    assert ana.roles_by_farm == {1: Role.MANAGER, 2: Role.MANAGER, 3: Role.OPERATOR}
    assert ana.farms_for(Resource.HARVESTS, READ) == {1, 2, 3}
    assert ana.farms_for(Resource.HARVESTS, WRITE) == {3}
    assert ana.farms_for(Resource.SENSORS, READ) == {1, 2}


def test_an_operator_has_no_sensor_access_at_all():
    operator = build((3, "operator"))

    assert not operator.can(Resource.SENSORS, READ)
    assert operator.farms_for(Resource.SENSORS, READ) == set()


def test_can_asks_whether_any_role_allows_the_action():
    operator = build((3, "operator"))

    assert operator.can(Resource.HARVESTS, WRITE)
    assert operator.can(Resource.CROPS, READ)
    assert not operator.can(Resource.CROPS, WRITE)
    assert not operator.can(Resource.FARMS, WRITE)


def test_two_roles_on_one_farm_grant_nothing_there():
    user = build((1, "manager"), (1, "operator"), (2, "operator"))

    assert user.roles_by_farm == {2: Role.OPERATOR}


def test_unknown_roles_and_farmless_non_admins_grant_nothing():
    user = build((1, "gardener"), (None, "manager"))

    assert not user.is_admin
    assert user.roles_by_farm == {}
    assert not user.can(Resource.CROPS, READ)


def test_a_user_without_permissions_can_do_nothing():
    nobody = CurrentUser(id=8, email="nobody@example.com")

    assert not nobody.can(Resource.REFERENCE, READ)
    assert nobody.farms_for(Resource.FARMS, READ) == set()


def test_an_admin_permission_tied_to_a_farm_grants_nothing():
    user = build((5, "admin"))

    assert not user.is_admin
    assert user.roles_by_farm == {}
    assert user.farms_for(Resource.FARMS, WRITE) == set()
