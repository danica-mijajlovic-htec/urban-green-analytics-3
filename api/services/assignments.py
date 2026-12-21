from collections.abc import Mapping, Sequence
from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"


def farm_problem(role: str, farm_count: int) -> str | None:
    # Why this role can't have that many farms or None if it can.
    if role == Role.ADMIN and farm_count != 0:
        return "An admin has no farms."
    if role == Role.MANAGER and farm_count < 1:
        return "A manager needs at least one farm."
    if role == Role.OPERATOR and farm_count != 1:
        return "An operator needs exactly one farm."
    return None


def assignments_problem(assignments: Mapping[str, Sequence[int]]) -> str | None:
    # Why these roles can't be held together or None if they can.
    if Role.ADMIN in assignments and len(assignments) > 1:
        return "An admin cannot have another role."
    farm_ids = [farm_id for ids in assignments.values() for farm_id in ids]
    if len(farm_ids) != len(set(farm_ids)):
        return "A farm can be listed under only one role."
    return None
