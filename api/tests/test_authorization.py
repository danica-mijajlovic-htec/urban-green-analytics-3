import re

import pytest

from api.main import app
from api.routers.auth import LOGIN_PATH, get_current_user
from api.services.authorization import POLICY, Principal, farm_ids_for, is_allowed

ROLES = ["admin", "manager", "operator"]
WRITES = ["POST", "PATCH", "DELETE"]

# The permission matrix, written out again so that a
# mistake in POLICY shows up here.
READERS = {
    "farms": ROLES,
    "sensors": ["admin", "manager"],
    "crops": ROLES,
    "harvests": ROLES,
    "cities": ROLES,
    "infrastructure-types": ROLES,
    "growing-system-types": ROLES,
    "crop-categories": ROLES,
    "quality-grades": ROLES,
    "sensor-types": ["admin", "manager"],
}
WRITERS = {
    "farms": ["admin"],
    "sensors": ["admin"],
    "crops": ["admin"],
    "harvests": ["admin", "operator"],
}

V1_OPERATIONS = [
    (method.upper(), path)
    for path, methods in app.openapi()["paths"].items()
    if path.startswith("/v1/") and path != LOGIN_PATH
    for method in methods
]


def principal(role: str) -> Principal:
    return Principal(user_id=1, grants=frozenset({(role, 1)}))


def allowed_roles(method: str, path: str) -> list[str]:
    table = READERS if method == "GET" else WRITERS
    return table.get(path.split("/")[2], [])


REFUSED = [
    (role, method, path)
    for method, path in V1_OPERATIONS
    for role in ROLES
    if role not in allowed_roles(method, path)
]


def test_the_policy_covers_exactly_the_resources_of_the_matrix():
    assert set(POLICY) == set(READERS)


def test_every_v1_route_has_a_policy_entry():
    assert {path.split("/")[2] for _, path in V1_OPERATIONS} <= set(POLICY)


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("resource", READERS)
def test_every_cell_of_the_matrix(role, resource):
    assert is_allowed(principal(role), resource, "GET") is (role in READERS[resource])
    for method in WRITES:
        expected = role in WRITERS.get(resource, [])
        assert is_allowed(principal(role), resource, method) is expected


def test_an_unknown_resource_role_or_user_is_refused():
    nobody = Principal(user_id=1, grants=frozenset())

    assert not is_allowed(principal("admin"), "invoices", "GET")
    assert not is_allowed(principal("guest"), "farms", "GET")
    assert not is_allowed(nobody, "farms", "GET")


def test_a_user_with_two_roles_gets_what_either_one_allows():
    both = Principal(user_id=1, grants=frozenset({("manager", 1), ("operator", 2)}))

    assert is_allowed(both, "sensors", "GET")
    assert is_allowed(both, "harvests", "POST")
    assert not is_allowed(both, "farms", "POST")


@pytest.mark.parametrize(("role", "method", "path"), REFUSED)
def test_every_endpoint_refuses_what_the_matrix_refuses(client, role, method, path):
    app.dependency_overrides[get_current_user] = lambda: principal(role)
    url = re.sub(r"\{[^}]+\}", "1", path)

    response = client.request(method, url)

    assert response.status_code == 403


def test_each_farm_list_follows_the_role_held_on_that_farm():
    anna = Principal(user_id=1, grants=frozenset({("manager", 1), ("operator", 2)}))
    admin = Principal(user_id=2, grants=frozenset({("admin", None)}))

    assert farm_ids_for(anna, "sensors", write=False) == {1}
    assert farm_ids_for(anna, "harvests", write=False) == {1, 2}
    assert farm_ids_for(anna, "harvests", write=True) == {2}
    assert farm_ids_for(anna, "farms", write=True) == frozenset()
    assert farm_ids_for(admin, "farms", write=True) is None


def test_a_row_without_a_farm_only_counts_for_an_admin():
    stray = Principal(user_id=1, grants=frozenset({("operator", None)}))

    assert farm_ids_for(stray, "harvests", write=True) == frozenset()
    assert farm_ids_for(stray, "harvests", write=False) == frozenset()
