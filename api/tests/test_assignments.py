import pytest

from api.services.assignments import assignments_problem, farm_problem


@pytest.mark.parametrize(
    ("role", "farms", "problem"),
    [
        ("admin", 0, None),
        ("admin", 1, "An admin has no farms."),
        ("manager", 0, "A manager needs at least one farm."),
        ("manager", 1, None),
        ("manager", 3, None),
        ("operator", 0, "An operator needs exactly one farm."),
        ("operator", 1, None),
        ("operator", 2, "An operator needs exactly one farm."),
        ("boss", 1, None),
    ],
)
def test_each_role_has_its_own_farm_rule(role, farms, problem):
    assert farm_problem(role, farms) == problem


@pytest.mark.parametrize(
    ("assignments", "problem"),
    [
        ({"admin": []}, None),
        ({"manager": [1, 2], "operator": [3]}, None),
        ({"admin": [], "operator": [1]}, "An admin cannot have another role."),
        ({"admin": [], "manager": [1]}, "An admin cannot have another role."),
        (
            {"manager": [1, 2], "operator": [2]},
            "A farm can be listed under only one role.",
        ),
    ],
)
def test_roles_are_checked_together(assignments, problem):
    assert assignments_problem(assignments) == problem
