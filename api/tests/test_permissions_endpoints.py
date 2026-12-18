import re

import pytest

from api.authorization import Principal
from api.main import app
from api.routers.auth import LOGIN_PATH, get_current_user

OPERATOR = Principal.from_permissions(3, [(35, "operator")])
MANAGER = Principal.from_permissions(2, [(35, "manager"), (36, "manager")])
NOBODY = Principal.from_permissions(5, [])


@pytest.fixture
def signed_in_as(client):
    def sign_in(principal: Principal) -> None:
        app.dependency_overrides[get_current_user] = lambda: principal

    return sign_in


def v1_operations():
    for path, operations in app.openapi()["paths"].items():
        if path.startswith("/v1/") and path != LOGIN_PATH:
            for method in operations:
                yield method.upper(), re.sub(r"\{[^}]+\}", "1", path)


@pytest.mark.parametrize(("method", "url"), list(v1_operations()))
def test_a_user_without_roles_is_refused_everywhere(client, signed_in_as, method, url):
    signed_in_as(NOBODY)

    response = client.request(method, url)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize(
    "url", ["/v1/sensors", "/v1/sensors/1", "/v1/sensors?farm_id=35"]
)
def test_an_operator_gets_no_sensor_data(client, signed_in_as, url):
    signed_in_as(OPERATOR)

    assert client.get(url).status_code == 403


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", "/v1/farms"),
        ("PATCH", "/v1/farms/35"),
        ("DELETE", "/v1/farms/35"),
        ("POST", "/v1/crops"),
        ("POST", "/v1/sensors"),
        ("POST", "/v1/harvests"),
        ("DELETE", "/v1/harvests/1"),
    ],
)
def test_a_manager_may_not_write(client, signed_in_as, method, url):
    signed_in_as(MANAGER)

    assert client.request(method, url).status_code == 403
