"""The kinds of user the seed data has, for tests.

Farms 1 and 2 belong to the manager and farm 3 to the operator. Farm 4
is next to the operator's farm and belongs to neither, so tests check
the operator against a neighbour, not only against an obvious stranger.
"""

from api.services.access import CurrentUser, Role

ADMIN = CurrentUser(id=1, email="admin@example.com", is_admin=True)
MANAGER = CurrentUser(
    id=2,
    email="manager@example.com",
    roles_by_farm={1: Role.MANAGER, 2: Role.MANAGER},
)
OPERATOR = CurrentUser(
    id=3, email="operator@example.com", roles_by_farm={3: Role.OPERATOR}
)
# Manager on one farm and operator on another.
MIXED = CurrentUser(
    id=4,
    email="mixed@example.com",
    roles_by_farm={2: Role.MANAGER, 4: Role.OPERATOR},
)
NOBODY = CurrentUser(id=5, email="nobody@example.com")
