from dataclasses import dataclass
from enum import StrEnum

from api.exceptions import ForbiddenError


class Resource(StrEnum):
    FARMS = "farms"
    SENSORS = "sensors"
    CROPS = "crops"
    HARVESTS = "harvests"
    REFERENCE = "reference"
    SENSOR_TYPES = "sensor-types"


class Action(StrEnum):
    READ = "read"
    WRITE = "write"


READ = frozenset({Action.READ})
FULL = frozenset({Action.READ, Action.WRITE})

PERMISSIONS: dict[str, dict[Resource, frozenset[Action]]] = {
    "admin": {
        Resource.FARMS: FULL,
        Resource.SENSORS: FULL,
        Resource.CROPS: FULL,
        Resource.HARVESTS: FULL,
        Resource.REFERENCE: READ,
        Resource.SENSOR_TYPES: READ,
    },
    "manager": {
        Resource.FARMS: READ,
        Resource.SENSORS: READ,
        Resource.CROPS: READ,
        Resource.HARVESTS: READ,
        Resource.REFERENCE: READ,
        Resource.SENSOR_TYPES: READ,
    },
    "operator": {
        Resource.FARMS: READ,
        Resource.CROPS: READ,
        Resource.HARVESTS: FULL,
        Resource.REFERENCE: READ,
    },
}

SCOPED_RESOURCES = frozenset(
    {
        Resource.FARMS,
        Resource.SENSORS,
        Resource.HARVESTS,
    }
)

type FarmScope = frozenset[int] | None


@dataclass(frozen=True, slots=True)
class PermissionGrant:
    role: str
    farm_id: int | None


@dataclass(frozen=True, slots=True)
class AuthorizationContext:
    grants: tuple[PermissionGrant, ...]

    def scope_for(
        self,
        resource: Resource,
        action: Action,
    ) -> FarmScope:
        """Return the allowed farm scope or deny the action."""
        farm_ids: set[int] = set()

        for grant in self.grants:
            role_permissions = PERMISSIONS.get(grant.role, {})
            allowed_actions = role_permissions.get(resource, frozenset())

            if action not in allowed_actions:
                continue

            if grant.role == "admin":
                if grant.farm_id is None:
                    return None
                continue

            if grant.farm_id is None:
                continue

            if resource not in SCOPED_RESOURCES:
                return None

            farm_ids.add(grant.farm_id)

        if not farm_ids:
            raise ForbiddenError("You do not have permission to perform this action.")

        return frozenset(farm_ids)
