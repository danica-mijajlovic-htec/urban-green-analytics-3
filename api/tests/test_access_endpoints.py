import pytest
from fastapi.routing import APIRoute

from api.main import app
from api.routers.auth import get_current_user
from api.services.access import CurrentUser, Role

MANAGER = CurrentUser(
    id=2,
    email="manager@example.com",
    roles_by_farm={1: Role.MANAGER, 2: Role.MANAGER},
)
OPERATOR = CurrentUser(
    id=3, email="operator@example.com", roles_by_farm={3: Role.OPERATOR}
)
NOBODY = CurrentUser(id=4, email="nobody@example.com")


def act_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def test_every_v1_route_checks_the_permission_matrix():
    unchecked = [
        f"{', '.join(sorted(route.methods))} {route.path}"
        for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith("/v1/")
        and not route.path.startswith("/v1/auth/")
        and not any(
            hasattr(dependency.dependency, "resource")
            for dependency in route.dependencies
        )
    ]

    assert unchecked == []


@pytest.mark.parametrize(
    ("user", "method", "path"),
    [
        (MANAGER, "POST", "/v1/farms"),
        (MANAGER, "PATCH", "/v1/farms/1"),
        (MANAGER, "DELETE", "/v1/farms/1"),
        (MANAGER, "POST", "/v1/sensors"),
        (MANAGER, "PATCH", "/v1/sensors/1"),
        (MANAGER, "DELETE", "/v1/sensors/1"),
        (MANAGER, "POST", "/v1/crops"),
        (MANAGER, "PATCH", "/v1/crops/1"),
        (MANAGER, "DELETE", "/v1/crops/1"),
        (MANAGER, "POST", "/v1/harvests"),
        (MANAGER, "PATCH", "/v1/harvests/1"),
        (MANAGER, "DELETE", "/v1/harvests/1"),
        (OPERATOR, "POST", "/v1/farms"),
        (OPERATOR, "PATCH", "/v1/farms/3"),
        (OPERATOR, "DELETE", "/v1/farms/3"),
        (OPERATOR, "GET", "/v1/sensors"),
        (OPERATOR, "GET", "/v1/sensors/1"),
        (OPERATOR, "POST", "/v1/sensors"),
        (OPERATOR, "PATCH", "/v1/sensors/1"),
        (OPERATOR, "DELETE", "/v1/sensors/1"),
        (OPERATOR, "POST", "/v1/crops"),
        (OPERATOR, "PATCH", "/v1/crops/1"),
        (OPERATOR, "DELETE", "/v1/crops/1"),
        (NOBODY, "GET", "/v1/farms"),
        (NOBODY, "GET", "/v1/crops"),
        (NOBODY, "GET", "/v1/quality-grades"),
    ],
)
def test_a_role_without_the_right_gets_403(client, user, method, path):
    act_as(user)

    response = client.request(method, path, json={})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
