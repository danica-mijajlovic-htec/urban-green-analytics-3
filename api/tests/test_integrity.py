from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from api.data_access.integrity import raise_conflict
from api.errors import ConflictError

MESSAGES = {"farms_name_key": "A farm with this name already exists."}


def integrity_error(constraint: str) -> IntegrityError:
    driver_error = SimpleNamespace(diag=SimpleNamespace(constraint_name=constraint))
    return IntegrityError("INSERT ...", {}, driver_error)


def test_known_unique_constraint_is_a_conflict() -> None:
    with pytest.raises(ConflictError, match="name already exists"):
        raise_conflict(integrity_error("farms_name_key"), MESSAGES)


@pytest.mark.parametrize(
    "constraint", ["farms_city_id_fkey", "farms_growing_beds_check"]
)
def test_other_integrity_errors_are_raised_unchanged(constraint: str) -> None:
    error = integrity_error(constraint)

    with pytest.raises(IntegrityError) as raised:
        raise_conflict(error, MESSAGES)

    assert raised.value is error
