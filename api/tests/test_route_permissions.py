import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from api.authorization import Permission, Principal, Resource
from api.error_handlers import register_error_handlers
from api.routers.authz import (
    AccessDep,
    authorized_router,
    get_access,
    get_principal,
)


def principal(role: str, farm_id: int | None = None) -> Principal:
    return Principal(1, (Permission(role, farm_id),))


def farms_of(access) -> dict:
    ids = access.farm_ids
    return {"farms": "all" if ids is None else sorted(ids)}


def build_client(user: Principal) -> TestClient:
    """A tiny app wired like main.py will be."""
    app = FastAPI()
    register_error_handlers(app)

    harvests = authorized_router(Resource.HARVEST, prefix="/harvests")

    @harvests.get("")
    def read(access: AccessDep):
        return farms_of(access)

    @harvests.post("", status_code=201)
    def create(access: AccessDep):
        return farms_of(access)

    @harvests.patch("/1")
    def update(access: AccessDep):
        return farms_of(access)

    @harvests.delete("/1", status_code=204)
    def delete():  # never asks for Access, still checked
        return None

    sensors = authorized_router(Resource.SENSOR, prefix="/sensors")

    @sensors.get("")
    def read_sensors(access: AccessDep):
        return farms_of(access)

    forgotten = APIRouter(prefix="/forgotten")

    @forgotten.get("")
    def oops():
        return {}

    v1 = APIRouter(prefix="/v1", dependencies=[Depends(get_access)])
    v1.include_router(harvests)
    v1.include_router(sensors)
    v1.include_router(forgotten)
    app.include_router(v1)
    app.dependency_overrides[get_principal] = lambda: user
    # A server error must come back as a 500 response, not be re-raised.
    return TestClient(app, raise_server_exceptions=False)


def test_an_operator_works_on_their_own_farm_only():
    client = build_client(principal("operator", 1))

    assert client.get("/v1/harvests").json() == {"farms": [1]}
    assert client.post("/v1/harvests").status_code == 201
    assert client.patch("/v1/harvests/1").json() == {"farms": [1]}
    assert client.delete("/v1/harvests/1").status_code == 204


def test_a_manager_reads_but_cannot_write():
    client = build_client(principal("manager", 2))

    assert client.get("/v1/harvests").json() == {"farms": [2]}
    for response in (
        client.post("/v1/harvests"),
        client.patch("/v1/harvests/1"),
        client.delete("/v1/harvests/1"),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"


def test_an_admin_is_not_limited_to_farms():
    client = build_client(principal("admin"))

    assert client.get("/v1/harvests").json() == {"farms": "all"}
    assert client.delete("/v1/harvests/1").status_code == 204


def test_an_operator_gets_403_on_sensors():
    client = build_client(principal("operator", 1))

    assert client.get("/v1/sensors").status_code == 403


def test_a_route_without_a_rule_is_refused_even_for_an_admin():
    client = build_client(principal("admin"))

    response = client.get("/v1/forgotten")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"


@pytest.mark.parametrize("methods", [["GET", "POST"], ["OPTIONS"], ["HEAD"]])
def test_a_route_needs_exactly_one_known_method(methods):
    router = authorized_router(Resource.FARM)

    with pytest.raises(ValueError):
        router.add_api_route("/x", lambda: None, methods=methods)
