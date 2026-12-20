"""Every cell of the permission matrix, through real HTTP.

Users are the ones from the seed data: Erika (admin), Max (manager of
farms 1 and 2) and Lena (operator of farm 1). Farm 2 is next to Lena's
farm, and farm 3 belongs to nobody in this test.

Harvests: 1 and 2 are on farm 1, 3 and 4 on farm 2, 5 and 6 on farm 3.
Sensors: sensor N is on farm N.
"""

import pytest

from api.main import app
from api.routers import auth as auth_module
from api.routers import health as health_module
from api.routers.authz import AuthorizedRoute

ERIKA = "erika@example.com"
MAX = "max@example.com"
LENA = "lena@example.com"

FARM = {
    "name": "New Farm",
    "street_address": "Main street 1",
    "city_id": 1,
    "latitude": 52.5,
    "longitude": 13.3,
    "infrastructure_type_id": 1,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 1000,
    "growing_beds": 100,
}
SENSOR = {"farm_id": 1, "sensor_type_id": 1, "serial_number": "NEW-1"}
CROP = {"name": "New Crop", "crop_category_id": 1, "description": "Crop."}
HARVEST = {
    "farm_id": 1,
    "crop_id": 1,
    "quality_grade_id": 1,
    "weight_kg": 5,
    "harvested_at": 1_000,
}


@pytest.fixture
def world(farm_store, harvest_store, crop_store, reference_store):
    """Three farms, one sensor each, two harvests each."""
    for number in (1, 2, 3):
        farm_store.add_farm(
            {**FARM, "name": f"Farm {number}", "created_at": 1, "updated_at": 1}
        )
        farm_store.add_sensor(
            {
                "farm_id": number,
                "sensor_type_id": 1,
                "serial_number": f"S-{number}",
                "created_at": 1,
                "updated_at": 1,
            }
        )
    # The harvest fake has a deleted farm 3. Here it is a live one.
    harvest_store.farms[3].is_deleted = False
    harvest_store.farms[3].name = "Farm 3"
    for number in (1, 2, 3):
        harvest_store.put(farm_id=number)
        harvest_store.put(farm_id=number)
    return farm_store, harvest_store


def ids(response) -> list[int]:
    return sorted(item["id"] for item in response.json()["items"])


# ---------- the matrix, cell by cell ----------

# (method, path, body, who gets through, who gets 403)
#
# "Through" means the request passed authorization: the status is not
# 403. What it returns after that is the job of the other tests.
CELLS = [
    # farms: admin all, manager and operator read only
    ("GET", "/v1/farms", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/farms/1", None, [ERIKA, MAX, LENA], []),
    ("POST", "/v1/farms", FARM, [ERIKA], [MAX, LENA]),
    ("PATCH", "/v1/farms/1", {"growing_beds": 5}, [ERIKA], [MAX, LENA]),
    ("DELETE", "/v1/farms/1", None, [ERIKA], [MAX, LENA]),
    # sensors: admin all, manager read only, operator nothing
    ("GET", "/v1/sensors", None, [ERIKA, MAX], [LENA]),
    ("GET", "/v1/sensors/1", None, [ERIKA, MAX], [LENA]),
    ("POST", "/v1/sensors", SENSOR, [ERIKA], [MAX, LENA]),
    ("PATCH", "/v1/sensors/1", {"serial_number": "X"}, [ERIKA], [MAX, LENA]),
    ("DELETE", "/v1/sensors/1", None, [ERIKA], [MAX, LENA]),
    # crops: admin all, manager and operator read only
    ("GET", "/v1/crops", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/crops/1", None, [ERIKA, MAX, LENA], []),
    ("POST", "/v1/crops", CROP, [ERIKA], [MAX, LENA]),
    ("PATCH", "/v1/crops/1", {"description": "New."}, [ERIKA], [MAX, LENA]),
    ("DELETE", "/v1/crops/1", None, [ERIKA], [MAX, LENA]),
    # harvests: admin all, manager read only, operator all on own farm
    ("GET", "/v1/harvests", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/harvests/1", None, [ERIKA, MAX, LENA], []),
    ("POST", "/v1/harvests", HARVEST, [ERIKA, LENA], [MAX]),
    ("PATCH", "/v1/harvests/1", {"weight_kg": 6}, [ERIKA, LENA], [MAX]),
    ("DELETE", "/v1/harvests/1", None, [ERIKA, LENA], [MAX]),
    # reference values: everybody, except sensor types for the operator
    ("GET", "/v1/cities", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/quality-grades", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/crop-categories", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/infrastructure-types", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/growing-system-types", None, [ERIKA, MAX, LENA], []),
    ("GET", "/v1/sensor-types", None, [ERIKA, MAX], [LENA]),
]


def cell_params(allowed: bool) -> list:
    params = []
    for method, path, body, through, refused in CELLS:
        for email in through if allowed else refused:
            name = email.split("@")[0]
            params.append(
                pytest.param(method, path, body, email, id=f"{method} {path} {name}")
            )
    return params


@pytest.mark.parametrize(("method", "path", "body", "email"), cell_params(allowed=True))
def test_allowed_cells_get_through(world, as_user, method, path, body, email):
    client = as_user(email)

    response = client.request(method, path, json=body)

    assert response.status_code != 403, response.text
    assert response.status_code < 500, response.text


@pytest.mark.parametrize(
    ("method", "path", "body", "email"), cell_params(allowed=False)
)
def test_refused_cells_get_403(world, as_user, method, path, body, email):
    client = as_user(email)

    response = client.request(method, path, json=body)

    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "forbidden"


def test_refused_writes_change_nothing(world, as_user):
    farms, harvests = world
    client = as_user(MAX)

    client.post("/v1/harvests", json=HARVEST)
    client.patch("/v1/harvests/1", json={"weight_kg": 6})
    client.delete("/v1/harvests/1")
    client.post("/v1/sensors", json=SENSOR)
    client.delete("/v1/farms/1")

    assert len(harvests.harvests) == 6
    assert harvests.harvests[1].is_deleted is False
    assert harvests.harvests[1].weight_kg == 10
    assert len(farms.sensors) == 3
    assert farms.farms[1].is_deleted is False


# ---------- authorization comes before validation ----------


def test_a_refused_request_gets_403_even_with_an_invalid_body(world, as_user):
    client = as_user(MAX)

    assert client.post("/v1/harvests", json={}).status_code == 403
    assert client.patch("/v1/harvests/1", json={"nope": 1}).status_code == 403


def test_no_token_is_401_not_403(world, as_user, client):
    as_user(LENA)
    del client.headers["Authorization"]

    assert client.get("/v1/harvests").status_code == 401


# ---------- scope: lists, filters and counts ----------


@pytest.mark.parametrize(
    ("email", "farms"),
    [(ERIKA, [1, 2, 3]), (MAX, [1, 2]), (LENA, [1])],
    ids=["admin", "manager", "operator"],
)
def test_harvest_list_holds_only_your_farms(world, as_user, email, farms):
    _, harvests = world
    client = as_user(email)

    response = client.get("/v1/harvests?limit=100")

    expected = [h.id for h in harvests.harvests.values() if h.farm_id in farms]
    assert ids(response) == sorted(expected)
    assert response.json()["total"] == len(expected)


def test_a_manager_harvest_list_has_nothing_of_farm_3(world, as_user):
    client = as_user(MAX)

    body = client.get("/v1/harvests?limit=100").json()

    assert {item["farm"]["id"] for item in body["items"]} == {1, 2}


def test_pagination_counts_only_your_rows(world, as_user):
    client = as_user(MAX)

    body = client.get("/v1/harvests?limit=1&offset=3&sort=created_at").json()

    assert body["total"] == 4
    assert len(body["items"]) == 1
    assert client.get("/v1/harvests?limit=1&offset=4").json()["items"] == []


@pytest.mark.parametrize("farm_id", [2, 3], ids=["neighbour", "stranger"])
def test_filtering_on_a_farm_that_is_not_yours_is_empty(world, as_user, farm_id):
    client = as_user(LENA)

    body = client.get(f"/v1/harvests?farm_id={farm_id}").json()

    assert body["items"] == []
    assert body["total"] == 0


def test_other_filters_never_widen_the_scope(world, as_user):
    client = as_user(LENA)

    response = client.get(
        "/v1/harvests",
        params={"crop_id": 1, "quality_grade_id": 1, "harvested_from": 0},
    )

    assert {h["farm"]["id"] for h in response.json()["items"]} == {1}


def test_manager_sees_only_their_sensors_and_farms(world, as_user):
    client = as_user(MAX)

    sensors = client.get("/v1/sensors").json()
    farms = client.get("/v1/farms").json()

    assert [s["farm_id"] for s in sensors["items"]] == [1, 2]
    assert sensors["total"] == 2
    assert [f["id"] for f in farms["items"]] == [1, 2]
    assert client.get("/v1/sensors?farm_id=3").json()["total"] == 0


def test_operator_sees_only_their_own_farm(world, as_user):
    client = as_user(LENA)

    farms = client.get("/v1/farms").json()

    assert [f["id"] for f in farms["items"]] == [1]
    assert farms["total"] == 1
    assert client.get("/v1/farms", params={"name": "Farm 2"}).json()["total"] == 0


# ---------- scope: one object (BOLA) ----------
# Lena works on farm 1. Harvest 3 is on farm 2, next to hers, and
# harvest 5 is on farm 3. Harvests 1 and 2 are hers.


@pytest.mark.parametrize("harvest_id", [3, 5], ids=["neighbour", "stranger"])
def test_an_operator_cannot_read_a_harvest_of_another_farm(world, as_user, harvest_id):
    client = as_user(LENA)

    response = client.get(f"/v1/harvests/{harvest_id}")

    assert response.status_code == 404


def test_another_farm_looks_exactly_like_a_missing_one(world, as_user):
    client = as_user(LENA)

    other = client.get("/v1/harvests/3")
    missing = client.get("/v1/harvests/999")

    assert other.status_code == missing.status_code == 404
    assert other.json()["error"]["code"] == missing.json()["error"]["code"]


@pytest.mark.parametrize("harvest_id", [3, 5], ids=["neighbour", "stranger"])
def test_an_operator_cannot_edit_a_harvest_of_another_farm(world, as_user, harvest_id):
    _, harvests = world
    client = as_user(LENA)

    response = client.patch(f"/v1/harvests/{harvest_id}", json={"weight_kg": 99})

    assert response.status_code == 404
    assert harvests.harvests[harvest_id].weight_kg == 10


@pytest.mark.parametrize("harvest_id", [3, 5], ids=["neighbour", "stranger"])
def test_an_operator_cannot_delete_a_harvest_of_another_farm(
    world, as_user, harvest_id
):
    _, harvests = world
    client = as_user(LENA)

    response = client.delete(f"/v1/harvests/{harvest_id}")

    assert response.status_code == 404
    assert harvests.harvests[harvest_id].is_deleted is False


@pytest.mark.parametrize(
    "farm_id", [2, 3, 999], ids=["neighbour", "stranger", "missing"]
)
def test_an_operator_cannot_log_a_harvest_on_another_farm(world, as_user, farm_id):
    _, harvests = world
    client = as_user(LENA)

    response = client.post("/v1/harvests", json={**HARVEST, "farm_id": farm_id})

    assert response.status_code == 403
    assert response.json()["error"]["details"][0]["field"] == "body.farm_id"
    assert len(harvests.harvests) == 6


@pytest.mark.parametrize(
    "farm_id", [2, 3, 999], ids=["neighbour", "stranger", "missing"]
)
def test_an_operator_cannot_move_a_harvest_to_another_farm(world, as_user, farm_id):
    _, harvests = world
    client = as_user(LENA)

    response = client.patch("/v1/harvests/1", json={"farm_id": farm_id})

    assert response.status_code == 403
    assert harvests.harvests[1].farm_id == 1


def test_an_operator_cannot_pull_a_harvest_in_from_another_farm(world, as_user):
    _, harvests = world
    client = as_user(LENA)

    response = client.patch("/v1/harvests/3", json={"farm_id": 1})

    assert response.status_code == 404
    assert harvests.harvests[3].farm_id == 2


def test_an_operator_works_on_their_own_harvests(world, as_user):
    _, harvests = world
    client = as_user(LENA)

    created = client.post("/v1/harvests", json=HARVEST)
    changed = client.patch("/v1/harvests/1", json={"weight_kg": 6})
    deleted = client.delete("/v1/harvests/2")

    assert created.status_code == 201
    assert changed.status_code == 200
    assert changed.json()["weight_kg"] == 6
    assert deleted.status_code == 204
    assert harvests.harvests[2].is_deleted is True


def test_an_operator_cannot_see_the_farm_next_door(world, as_user):
    client = as_user(LENA)

    assert client.get("/v1/farms/1").status_code == 200
    assert client.get("/v1/farms/2").status_code == 404
    assert client.get("/v1/farms/3").status_code == 404


def test_a_manager_sees_both_their_farms_and_nothing_else(world, as_user):
    client = as_user(MAX)

    assert client.get("/v1/harvests/3").status_code == 200
    assert client.get("/v1/harvests/5").status_code == 404
    assert client.get("/v1/sensors/2").status_code == 200
    assert client.get("/v1/sensors/3").status_code == 404
    assert client.get("/v1/farms/3").status_code == 404


def test_an_admin_sees_everything_and_a_missing_farm_is_422(world, as_user):
    client = as_user(ERIKA)

    assert client.get("/v1/harvests/5").status_code == 200
    assert client.get("/v1/sensors/3").status_code == 200
    assert client.get("/v1/farms/3").status_code == 200
    created = client.post("/v1/harvests", json={**HARVEST, "farm_id": 999})
    assert created.status_code == 422


# ---------- the operator gets no sensor data at all ----------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/sensors"),
        ("GET", "/v1/sensors/1"),
        ("GET", "/v1/sensors/3"),
        ("GET", "/v1/sensors?farm_id=1"),
        ("GET", "/v1/sensor-types"),
        ("POST", "/v1/sensors"),
        ("PATCH", "/v1/sensors/1"),
        ("DELETE", "/v1/sensors/1"),
    ],
)
def test_an_operator_gets_nothing_about_sensors(world, as_user, method, path):
    client = as_user(LENA)

    response = client.request(method, path, json={} if method != "GET" else None)

    assert response.status_code == 403


def test_no_other_endpoint_carries_sensor_data_to_an_operator(world, as_user):
    client = as_user(LENA)

    for path in ("/v1/farms", "/v1/farms/1", "/v1/harvests", "/v1/harvests/1"):
        assert "sensor" not in client.get(path).text.lower()


# ---------- permissions are read per request ----------


def test_a_user_without_permissions_may_do_nothing(world, as_user, client):
    as_user(LENA)
    as_user.users.permissions[3] = []

    assert client.get("/v1/harvests").status_code == 403
    assert client.get("/v1/cities").status_code == 403


def test_taking_a_farm_away_works_on_the_next_request(world, as_user, client):
    as_user(MAX)
    assert client.get("/v1/harvests/3").status_code == 200

    as_user.users.permissions[2] = [("manager", 1)]

    assert client.get("/v1/harvests/3").status_code == 404


# ---------- no route can be left without a rule ----------


def all_routes(routes):
    """Every real route, also inside included routers."""
    for route in routes:
        if hasattr(route, "endpoint"):
            yield route
            continue
        inner = getattr(route, "original_router", None)
        assert inner is not None, f"Can't look inside {type(route).__name__}"
        yield from all_routes(inner.routes)


def test_every_route_except_login_and_health_has_a_permission_rule():
    open_modules = {auth_module.__name__, health_module.__name__}
    routes = list(all_routes(app.routes))

    unchecked = [
        route.name
        for route in routes
        if route.endpoint.__module__.startswith("api.")
        and route.endpoint.__module__ not in open_modules
        and not isinstance(route, AuthorizedRoute)
    ]

    assert unchecked == []
    # Guard against a walk that silently finds nothing.
    assert sum(isinstance(route, AuthorizedRoute) for route in routes) >= 26
