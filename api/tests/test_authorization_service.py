import pytest

from api.exceptions import ForbiddenError
from api.services.authorization import (
    Action,
    AuthorizationContext,
    PermissionGrant,
    Resource,
)


@pytest.mark.parametrize(
    ("role", "resource", "can_read", "can_write"),
    [
        ("admin", Resource.FARMS, True, True),
        ("admin", Resource.SENSORS, True, True),
        ("admin", Resource.CROPS, True, True),
        ("admin", Resource.HARVESTS, True, True),
        ("admin", Resource.REFERENCE, True, False),
        ("admin", Resource.SENSOR_TYPES, True, False),
        ("admin", Resource.USERS, True, True),
        ("manager", Resource.FARMS, True, False),
        ("manager", Resource.SENSORS, True, False),
        ("manager", Resource.CROPS, True, False),
        ("manager", Resource.HARVESTS, True, False),
        ("manager", Resource.REFERENCE, True, False),
        ("manager", Resource.SENSOR_TYPES, True, False),
        ("manager", Resource.USERS, False, False),
        ("operator", Resource.FARMS, True, False),
        ("operator", Resource.SENSORS, False, False),
        ("operator", Resource.CROPS, True, False),
        ("operator", Resource.HARVESTS, True, True),
        ("operator", Resource.REFERENCE, True, False),
        ("operator", Resource.SENSOR_TYPES, False, False),
        ("operator", Resource.USERS, False, False),
    ],
)
@pytest.mark.parametrize("action", [Action.READ, Action.WRITE])
def test_permission_matrix(
    role,
    resource,
    can_read,
    can_write,
    action,
):
    farm_id = None if role == "admin" else 5

    context = AuthorizationContext(
        grants=(PermissionGrant(role, farm_id),),
    )

    allowed = can_read if action == Action.READ else can_write

    if not allowed:
        with pytest.raises(ForbiddenError):
            context.scope_for(resource, action)
        return

    scope = context.scope_for(resource, action)

    if role == "admin" or resource in {
        Resource.CROPS,
        Resource.REFERENCE,
        Resource.SENSOR_TYPES,
    }:
        assert scope is None
    else:
        assert scope == frozenset({5})


def test_manager_scope_contains_all_assigned_farms():
    context = AuthorizationContext(
        grants=(
            PermissionGrant("manager", 5),
            PermissionGrant("manager", 12),
            PermissionGrant("manager", 18),
        ),
    )

    assert context.scope_for(
        Resource.HARVESTS,
        Action.READ,
    ) == frozenset({5, 12, 18})


def test_permissions_preserve_role_and_farm_relationship():
    context = AuthorizationContext(
        grants=(
            PermissionGrant("manager", 5),
            PermissionGrant("operator", 6),
        ),
    )

    assert context.scope_for(
        Resource.HARVESTS,
        Action.READ,
    ) == frozenset({5, 6})

    assert context.scope_for(
        Resource.HARVESTS,
        Action.WRITE,
    ) == frozenset({6})


@pytest.mark.parametrize(
    "grants",
    [
        (),
        (PermissionGrant("unknown", 5),),
        (PermissionGrant("operator", None),),
        (PermissionGrant("manager", None),),
        (PermissionGrant("admin", 5),),
    ],
)
def test_invalid_or_missing_grants_are_denied(grants):
    context = AuthorizationContext(grants=grants)

    with pytest.raises(ForbiddenError):
        context.scope_for(Resource.HARVESTS, Action.READ)


def test_duplicate_grants_do_not_duplicate_scope():
    context = AuthorizationContext(
        grants=(
            PermissionGrant("manager", 5),
            PermissionGrant("manager", 5),
        ),
    )

    assert context.scope_for(
        Resource.FARMS,
        Action.READ,
    ) == frozenset({5})
