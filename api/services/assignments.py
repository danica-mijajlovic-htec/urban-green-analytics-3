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
