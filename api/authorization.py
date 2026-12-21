from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import IntEnum


class Access(IntEnum):
    NONE = 0
    READ = 1
    WRITE = 2


ADMIN = "admin"
MANAGER = "manager"
OPERATOR = "operator"

# The matrix from the project overview. A resource that is missing
# here, or a role missing for a resource, gets no access at all.
RULES: dict[str, dict[str, Access]] = {
    "farms": {ADMIN: Access.WRITE, MANAGER: Access.READ, OPERATOR: Access.READ},
    "sensors": {ADMIN: Access.WRITE, MANAGER: Access.READ},
    "crops": {ADMIN: Access.WRITE, MANAGER: Access.READ, OPERATOR: Access.READ},
    "harvests": {ADMIN: Access.WRITE, MANAGER: Access.READ, OPERATOR: Access.WRITE},
    "reference": {ADMIN: Access.READ, MANAGER: Access.READ, OPERATOR: Access.READ},
}


def access(resource: str, role: str) -> Access:
    return RULES.get(resource, {}).get(role, Access.NONE)


@dataclass(frozen=True)
class FarmScope:
    """The farms a rule reaches. None means every farm."""

    farm_ids: frozenset[int] | None

    @property
    def is_empty(self) -> bool:
        return self.farm_ids is not None and not self.farm_ids

    def includes(self, farm_id: int) -> bool:
        return self.farm_ids is None or farm_id in self.farm_ids


EVERY_FARM = FarmScope(None)


@dataclass(frozen=True)
class Principal:
    """The caller: admin or not, and their roles on each farm."""

    user_id: int
    is_admin: bool = False
    roles_by_farm: dict[int, frozenset[str]] = field(default_factory=dict)

    @classmethod
    def from_permissions(
        cls, user_id: int, permissions: Iterable[tuple[int | None, str]]
    ) -> "Principal":
        """Build from (farm_id, role) rows; an admin row has no farm."""
        is_admin = False
        roles: dict[int, set[str]] = {}
        for farm_id, role in permissions:
            if farm_id is None:
                # Only an admin row may have no farm.
                is_admin = is_admin or role == ADMIN
            elif role != ADMIN:
                # An admin row tied to a farm doesn't fit the model, so
                # it grants nothing rather than admin rights on a farm.
                roles.setdefault(farm_id, set()).add(role)
        return cls(
            user_id=user_id,
            is_admin=is_admin,
            roles_by_farm={farm: frozenset(r) for farm, r in roles.items()},
        )

    def farms_for(self, resource: str, needed: Access) -> FarmScope:
        """The farms where one of the caller's roles allows `needed`."""
        if self.is_admin and access(resource, ADMIN) >= needed:
            return EVERY_FARM
        return FarmScope(
            frozenset(
                farm_id
                for farm_id, roles in self.roles_by_farm.items()
                if any(access(resource, role) >= needed for role in roles)
            )
        )

    def may(self, resource: str, needed: Access) -> bool:
        """True if the caller may do `needed` on at least one farm."""
        return not self.farms_for(resource, needed).is_empty
