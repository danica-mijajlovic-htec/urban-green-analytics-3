import pytest
from fastapi.routing import APIRoute

from api.data_access.crops import get_crop_repository
from api.data_access.reference import get_reference_repository
from api.main import app
from api.routers.auth import get_current_user
from api.services.access import CurrentUser, Role
from api.tests.fake_crop_store import FakeCropStore
from api.tests.test_reference_endpoints import ROWS, FakeReferenceStore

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


@pytest.fixture
def crop_store(client):
    fake = FakeCropStore()
    app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


@pytest.fixture
def reference_store(client):
    app.dependency_overrides[get_reference_repository] = FakeReferenceStore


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


SCOPED_USERS = pytest.mark.parametrize(
    "user", [MANAGER, OPERATOR], ids=["manager", "operator"]
)


@SCOPED_USERS
def test_every_role_reads_crops(client, crop_store, user):
    act_as(user)

    assert client.get("/v1/crops").status_code == 200
    # 404, not 403: the role check let the request through to the
    # service, which then found no crop 999.
    assert client.get("/v1/crops/999").status_code == 404


# Reference values aren't in the matrix. Every signed-in user may read
# them, operators included for sensor types: a type is a lookup value,
# not data from a sensor.
@SCOPED_USERS
@pytest.mark.parametrize("kind", list(ROWS))
def test_every_role_reads_reference_values(client, reference_store, user, kind):
    act_as(user)

    assert client.get(f"/v1/{kind}").status_code == 200
