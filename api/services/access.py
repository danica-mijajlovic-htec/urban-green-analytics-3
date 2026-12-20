"""Who may do what, defined once for the whole API.

A user's role belongs to a farm, not to the user: someone can be a
manager on some farms and an operator on others, but has one role per
farm. An admin permission has no farm and covers every farm.

PERMISSIONS is the permission matrix. Everything else asks it through
CurrentUser.can() and CurrentUser.farms_for(), so no endpoint repeats
a rule.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"


class Resource(StrEnum):
    FARMS = "farms"
    SENSORS = "sensors"
    CROPS = "crops"
    HARVESTS = "harvests"
    REFERENCE = "reference"


class Action(StrEnum):
    READ = "read"
    WRITE = "write"


NONE: frozenset[Action] = frozenset()
READ_ONLY = frozenset({Action.READ})
FULL = frozenset({Action.READ, Action.WRITE})

PERMISSIONS: Mapping[Role, Mapping[Resource, frozenset[Action]]] = {
    Role.ADMIN: {resource: FULL for resource in Resource},
    Role.MANAGER: {
        Resource.FARMS: READ_ONLY,
        Resource.SENSORS: READ_ONLY,
        Resource.CROPS: READ_ONLY,
        Resource.HARVESTS: READ_ONLY,
        Resource.REFERENCE: READ_ONLY,
    },
    Role.OPERATOR: {
        Resource.FARMS: READ_ONLY,
        Resource.SENSORS: NONE,
        Resource.CROPS: READ_ONLY,
        Resource.HARVESTS: FULL,
        Resource.REFERENCE: READ_ONLY,
    },
}


@dataclass(frozen=True)
class CurrentUser:
    """The signed-in user and the role they have on each farm"""

    id: int
    email: str
    is_admin: bool = False
    roles_by_farm: Mapping[int, Role] = field(default_factory=dict)

    def can(self, resource: Resource, action: Action) -> bool:
        """Whether any of the user's role allows the action anywhere"""

        if self.is_admin:
            return True
        return any(
            action in PERMISSIONS[role][resource]
            for role in set(self.roles_by_farm.values())
        )

    def farms_for(self, resource: Resource, action: Action) -> frozenset[int] | None:
        """The farms where the user may do the action.

        None means every farm, which only admins get. An empty set means
        no farm at all.
        """
        if self.is_admin:
            return None
        return frozenset(
            farm_id
            for farm_id, role in self.roles_by_farm.items()
            if action in PERMISSIONS[role][resource]
        )


def build_current_user(
    user: Any, permissions: Iterable[tuple[int | None, str]]
) -> CurrentUser:
    """Turn the user's permission rows into a CurrentUser.

    Anything unclear grants nothing: an unknown role, a permission with
    no farm for a role other than admin, and a farm with two different
    roles, which breaks the one-role-per-farm rule.
    """
    is_admin = False
    roles: dict[int, Role] = {}
    conflicting: set[int] = set()

    for farm_id, role_name in permissions:
        try:
            role = Role(role_name)
        except ValueError:
            continue
        if role is Role.ADMIN:
            is_admin = is_admin or farm_id is None
            continue
        if farm_id is None:
            continue
        if roles.get(farm_id, role) is not role:
            conflicting.add(farm_id)
        roles[farm_id] = role
    for farm_id in conflicting:
        del roles[farm_id]
    return CurrentUser(
        id=user.id, email=user.email, is_admin=is_admin, roles_by_farm=roles
    )
