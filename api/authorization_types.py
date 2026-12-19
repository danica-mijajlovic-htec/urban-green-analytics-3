from dataclasses import dataclass

# None means unrestricted access; an empty set permits no farms.
type FarmScope = frozenset[int] | None


@dataclass(frozen=True, slots=True)
class PermissionGrant:
    role: str
    farm_id: int | None
