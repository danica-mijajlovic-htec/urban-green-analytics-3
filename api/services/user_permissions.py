from collections.abc import Sequence

from api.authorization_types import PermissionGrant


def validate_permissions(grants: Sequence[PermissionGrant]) -> None:
    """Validate the combination of role and farm assignments."""
    if not grants:
        raise ValueError("A user must have at least one role.")

    farm_ids: set[int] = set()
    operator_count = 0

    for grant in grants:
        if grant.role not in {"admin", "manager", "operator"}:
            raise ValueError("Unknown role.")

        if grant.role == "admin":
            if grant.farm_id is not None:
                raise ValueError("An admin cannot have a farm.")

            if len(grants) != 1:
                raise ValueError("An admin cannot have other assignments.")

            continue

        if grant.farm_id is None:
            raise ValueError("A manager or operator must have a farm.")

        if grant.farm_id in farm_ids:
            raise ValueError("A user can have only one role per farm.")

        farm_ids.add(grant.farm_id)

        if grant.role == "operator":
            operator_count += 1

    if operator_count > 1:
        raise ValueError("An operator can have only one farm.")
