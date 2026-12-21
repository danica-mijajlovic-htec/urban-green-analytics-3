from types import SimpleNamespace

import pytest
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from api.data_access.users import get_user_repository
from api.error_handlers import register_error_handlers
from api.exceptions import ForbiddenError
from api.main import app
from api.routers import crops, farms, harvests, reference, sensors, users
from api.routers.auth import LOGIN_PATH, get_current_user
from api.routers.authorization import (
    AuthorizationRequirement,
    ScopeDep,
    get_request_scope,
    get_requirement,
    requires,
)
from api.services.authorization import (
    Action,
    AuthorizationContext,
    PermissionGrant,
    Resource,
)


def test_requires_preserves_original_function():
    def endpoint():
        return "result"

    decorated = requires(
        Resource.HARVESTS,
        Action.READ,
    )(endpoint)

    assert decorated is endpoint
    assert decorated() == "result"
    assert get_requirement(decorated) == AuthorizationRequirement(
        Resource.HARVESTS,
        Action.READ,
    )


def test_all_protected_endpoints_declare_authorization():
    declared = set()

    for module in (farms, sensors, crops, harvests, reference, users):
        for route in module.router.routes:
            if not isinstance(route, APIRoute):
                continue

            assert get_requirement(route.endpoint) is not None, route.name

            declared.update(
                (f"/v1{route.path}", method.lower()) for method in route.methods
            )

    protected = {
        (path, method)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/v1/") and path != LOGIN_PATH
        for method in operations
    }

    assert declared == protected


class PermissionStore:
    def __init__(self, grants):
        self.grants = grants
        self.calls = 0

    def list_permission_grants(self, user_id):
        assert user_id == 1
        self.calls += 1
        return self.grants


@pytest.fixture
def create_client():
    def create(grants):
        store = PermissionStore(grants)

        test_app = FastAPI()
        register_error_handlers(test_app)

        router = APIRouter(
            prefix="/v1",
            dependencies=[Depends(get_request_scope)],
        )

        @router.get("/harvests")
        @requires(Resource.HARVESTS, Action.READ)
        def list_harvests(scope: ScopeDep):
            return {"scope": sorted(scope) if scope is not None else None}

        @router.patch("/harvests/{harvest_id}")
        @requires(Resource.HARVESTS, Action.WRITE)
        def update_harvest(harvest_id: int):
            return {"id": harvest_id}

        @router.post("/harvests/search")
        @requires(Resource.HARVESTS, Action.READ)
        def search_harvests():
            return {"items": []}

        @router.get("/undeclared")
        def undeclared_endpoint():
            return {"unexpected": True}

        test_app.include_router(router)

        test_app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)

        test_app.dependency_overrides[get_user_repository] = lambda: store

        return TestClient(test_app), store

    return create


def test_permissions_are_loaded_once_per_request(create_client):
    client, store = create_client(
        (
            PermissionGrant("manager", 1),
            PermissionGrant("manager", 3),
        )
    )

    with client:
        response = client.get("/v1/harvests")

    assert response.status_code == 200
    assert response.json() == {"scope": [1, 3]}
    assert store.calls == 1


def test_admin_has_unrestricted_scope(create_client):
    client, store = create_client((PermissionGrant("admin", None),))

    with client:
        response = client.get("/v1/harvests")

    assert response.status_code == 200
    assert response.json() == {"scope": None}
    assert store.calls == 1


def test_manager_cannot_write_harvests(create_client):
    client, _ = create_client((PermissionGrant("manager", 1),))

    with client:
        response = client.patch("/v1/harvests/1")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_authorization_uses_action_not_http_method(create_client):
    client, _ = create_client((PermissionGrant("manager", 1),))

    with client:
        response = client.post("/v1/harvests/search")

    assert response.status_code == 200


def test_endpoint_without_requirement_is_denied(create_client):
    client, _ = create_client((PermissionGrant("admin", None),))

    with client:
        response = client.get("/v1/undeclared")

    assert response.status_code == 403


def test_request_without_endpoint_is_denied():
    request = Request({"type": "http", "method": "GET"})
    context = AuthorizationContext(grants=())

    with pytest.raises(ForbiddenError):
        get_request_scope(request, context)
