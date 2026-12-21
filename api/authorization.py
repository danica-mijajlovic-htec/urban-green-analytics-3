"""Who may do what, in one place.

The matrix below is the only place that says what a role may do.
Routers, services and repositories ask this module and never look
at role names themselves.

Two questions are answered separately:

* May this role do this action on this kind of resource at all?
  If not, the answer is "forbidden" (403).
* On which farms? That is an Access, which the data layer turns
  into a WHERE clause. A row outside it simply isn't found (404).
"""

from dataclasses import dataclass
from enum import StrEnum

from api.exceptions import ForbiddenError


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"


class Resource(StrEnum):
    FARM = "farm"
    SENSOR = "sensor"
    SENSOR_TYPE = "sensor_type"
    CROP = "crop"
    HARVEST = "harvest"
    REFERENCE = "reference"  # cities, grades, categories, system types


class Action(StrEnum):
    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class Scope(StrEnum):
    NONE = "none"  # not allowed
    OWN_FARMS = "own_farms"  # only the farms the user is assigned to
    ALL = "all"  # no farm restriction (also for data without a farm)


@dataclass(frozen=True)
class Grant:
    read: Scope
    write: Scope  # create, update and delete


ALL, OWN, NONE = Scope.ALL, Scope.OWN_FARMS, Scope.NONE

# Rows marked "decision" are not in the ticket's table.
MATRIX: dict[Role, dict[Resource, Grant]] = {
    Role.ADMIN: {resource: Grant(ALL, ALL) for resource in Resource},
    Role.MANAGER: {
        Resource.FARM: Grant(OWN, NONE),  # decision
        Resource.SENSOR: Grant(OWN, NONE),
        Resource.SENSOR_TYPE: Grant(ALL, NONE),  # decision
        Resource.CROP: Grant(ALL, NONE),
        Resource.HARVEST: Grant(OWN, NONE),
        Resource.REFERENCE: Grant(ALL, NONE),  # decision
    },
    Role.OPERATOR: {
        Resource.FARM: Grant(OWN, NONE),  # decision
        Resource.SENSOR: Grant(NONE, NONE),
        Resource.SENSOR_TYPE: Grant(NONE, NONE),  # decision
        Resource.CROP: Grant(ALL, NONE),
        Resource.HARVEST: Grant(OWN, OWN),
        Resource.REFERENCE: Grant(ALL, NONE),  # decision
    },
}


def scope_of(role: Role, resource: Resource, action: Action) -> Scope:
    grant = MATRIX[role][resource]
    return grant.read if action is Action.READ else grant.write


@dataclass(frozen=True)
class Access:
    """The farms a request may touch. None means every farm."""

    farm_ids: frozenset[int] | None

    @property
    def is_unrestricted(self) -> bool:
        return self.farm_ids is None

    def allows_farm(self, farm_id: int) -> bool:
        return self.farm_ids is None or farm_id in self.farm_ids

    def require_farm(self, farm_id: int) -> None:
        """Refuse a farm the caller may not use, existing or not."""
        if not self.allows_farm(farm_id):
            raise ForbiddenError(
                "You may not use this farm.",
                [{"field": "body.farm_id", "message": "Not one of your farms."}],
            )


@dataclass(frozen=True)
class Permission:
    """One row of user_permissions: a role, on one farm or on none."""

    role: str
    farm_id: int | None


@dataclass(frozen=True)
class Principal:
    """Who is calling and what their permission rows add up to."""

    user_id: int
    permissions: tuple[Permission, ...]

    def access(self, resource: Resource, action: Action) -> Access | None:
        """The farms the action may use, or None if refused."""
        farm_ids: set[int] = set()
        for permission in self.permissions:
            try:
                role = Role(permission.role)
            except ValueError:
                continue  # a role this code doesn't know grants nothing

            if (role is Role.ADMIN) != (permission.farm_id is None):
                continue  # invalid role/farm combination grants nothing

            scope = scope_of(role, resource, action)
            if scope is Scope.ALL:
                return Access(None)
            if scope is Scope.OWN_FARMS and permission.farm_id is not None:
                farm_ids.add(permission.farm_id)
        return Access(frozenset(farm_ids)) if farm_ids else None

    def require(self, resource: Resource, action: Action) -> Access:
        access = self.access(resource, action)
        if access is None:
            raise ForbiddenError("Your role does not allow this action.")
        return access
