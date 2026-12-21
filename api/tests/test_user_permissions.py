import pytest

from api.authorization_types import PermissionGrant
from api.services.user_permissions import validate_permissions


@pytest.mark.parametrize(
    "grants",
    [
        [PermissionGrant("admin", None)],
        [PermissionGrant("manager", 1)],
        [PermissionGrant("operator", 1)],
        [
            PermissionGrant("manager", 1),
            PermissionGrant("manager", 2),
        ],
        [
            PermissionGrant("manager", 1),
            PermissionGrant("operator", 2),
        ],
    ],
)
def test_valid_permissions(grants):
    validate_permissions(grants)


@pytest.mark.parametrize(
    "grants",
    [
        [],
        [PermissionGrant("unknown", 1)],
        [PermissionGrant("admin", 1)],
        [PermissionGrant("manager", None)],
        [PermissionGrant("operator", None)],
        [
            PermissionGrant("admin", None),
            PermissionGrant("manager", 1),
        ],
        [
            PermissionGrant("admin", None),
            PermissionGrant("admin", None),
        ],
        [
            PermissionGrant("manager", 1),
            PermissionGrant("manager", 1),
        ],
        [
            PermissionGrant("manager", 1),
            PermissionGrant("operator", 1),
        ],
        [
            PermissionGrant("operator", 1),
            PermissionGrant("operator", 2),
        ],
    ],
)
def test_invalid_permissions(grants):
    with pytest.raises(ValueError):
        validate_permissions(grants)
