from dataclasses import dataclass

ADMIN = "admin"

READ = "read"
FULL = "full"

FORBIDDEN = "You do not have permission to do this."

ANY_ROLE_READS = {"admin": READ, "manager": READ, "operator": READ}

# Keyed by the first path segment after /v1.
# Unlisted resources or roles are denied until added here.
POLICY = {
    "farms": {"admin": FULL, "manager": READ, "operator": READ},
    "sensors": {"admin": FULL, "manager": READ},
    "crops": {"admin": FULL, "manager": READ, "operator": READ},
    "harvests": {"admin": FULL, "manager": READ, "operator": FULL},
    "cities": ANY_ROLE_READS,
    "infrastructure-types": ANY_ROLE_READS,
    "growing-system-types": ANY_ROLE_READS,
    "crop-categories": ANY_ROLE_READS,
    "quality-grades": ANY_ROLE_READS,
    # Operators get no sensor data at all, and this is sensor data.
    "sensor-types": {"admin": READ, "manager": READ},
}


@dataclass(frozen=True)
class Principal:
    user_id: int
    grants: frozenset[tuple[str, int | None]]  # (role, farm id); only admins lack farms


def role_permits(role: str, resource: str, write: bool) -> bool:
    level = POLICY.get(resource, {}).get(role)
    return level == FULL or (level == READ and not write)


def is_allowed(principal: Principal, resource: str, method: str) -> bool:
    write = method != "GET"
    return any(role_permits(role, resource, write) for role, _ in principal.grants)


def farm_ids_for(
    principal: Principal, resource: str, *, write: bool
) -> frozenset[int] | None:
    """The farms where one of the principal's roles allows this.
    None means every farm.
    """
    farm_ids = set()
    for role, farm_id in principal.grants:
        if role_permits(role, resource, write):
            if farm_id is not None:
                farm_ids.add(farm_id)
            elif role == ADMIN:
                return None
    return frozenset(farm_ids)
