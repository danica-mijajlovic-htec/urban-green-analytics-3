import re
import time

import pytest
from fastapi.routing import APIRoute

from api.data_access.farms import get_farm_repository
from api.data_access.health import get_health_repository
from api.main import app
from api.services.security import create_access_token
from api.tests.conftest import JWT_SECRET
from api.tests.fake_farm_store import FakeFarmSensorStore

NOW = int(time.time())
OPEN_ROUTES = {"/v1/auth/login"}


def protected_routes():
    def collect(routes, prefix=""):
        result = []

        for route in routes:
            if isinstance(route, APIRoute):
                path = prefix + route.path

                if path.startswith("/v1") and path not in OPEN_ROUTES:
                    result.extend(
                        (method, re.sub(r"\{[^}]+\}", "1", path))
                        for method in route.methods
                    )

            elif hasattr(route, "original_router"):
                context = route.include_context
                result.extend(
                    collect(
                        route.original_router.routes,
                        prefix + context.prefix,
                    )
                )

        return result

    return sorted(collect(app.routes))


def token(**changes) -> str:
    options = {"secret": JWT_SECRET, "expires_in": 3600, "now": NOW, **changes}
    return create_access_token(1, **options)


def tampered_signature() -> str:
    header, payload, _ = token().split(".")
    return f"{header}.{payload}.{'A' * 43}"


class ReachableDatabase:
    def is_database_reachable(self):
        return True


@pytest.mark.parametrize(("method", "path"), protected_routes())
def test_every_endpoint_but_login_needs_a_token(anonymous_client, method, path):
    response = anonymous_client.request(method, path)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param(None, id="missing"),
        pytest.param("Basic dXNlcjpwYXNz", id="wrong scheme"),
        pytest.param("Bearer not-a-token", id="malformed"),
        pytest.param(f"Bearer {tampered_signature()}", id="tampered"),
        pytest.param(f"Bearer {token(now=NOW - 7200)}", id="expired"),
    ],
)
def test_an_invalid_token_gets_a_401_in_the_shared_error_format(
    anonymous_client, authorization
):
    headers = {"Authorization": authorization} if authorization else {}

    response = anonymous_client.get("/v1/farms", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {
        "error": {
            "code": "unauthorized",
            "message": "Missing, invalid or expired token.",
            "details": [],
        }
    }


def test_a_valid_token_is_accepted(anonymous_client):
    app.dependency_overrides[get_farm_repository] = FakeFarmSensorStore

    response = anonymous_client.get(
        "/v1/farms", headers={"Authorization": f"Bearer {token()}"}
    )

    assert response.status_code == 200


def test_health_and_the_docs_need_no_token(anonymous_client):
    app.dependency_overrides[get_health_repository] = ReachableDatabase

    assert anonymous_client.get("/health").status_code == 200
    assert anonymous_client.get("/docs").status_code == 200
    assert anonymous_client.get("/openapi.json").status_code == 200
