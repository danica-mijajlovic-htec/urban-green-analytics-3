import pytest
from fastapi.routing import APIRoute

from api.data_access.crops import get_crop_repository
from api.data_access.harvests import get_harvest_repository
from api.data_access.reference import get_reference_repository
from api.main import app
from api.routers.auth import get_current_user
from api.tests.fake_crop_store import FakeCropStore
from api.tests.fake_harvest_store import FakeHarvestStore, _ref
from api.tests.test_reference_endpoints import ROWS, FakeReferenceStore
from api.tests.users import ADMIN, MANAGER, MIXED, NOBODY, OPERATOR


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


def add_farms(store, count=4):
    """Farms 1..count; odd ones in city 1, even ones in city 2."""
    for n in range(1, count + 1):
        store.add_farm(
            {
                "name": f"Farm {n}",
                "street_address": "Street 1",
                "city_id": 1 if n % 2 else 2,
                "latitude": 52.5,
                "longitude": 13.3,
                "infrastructure_type_id": 1,
                "growing_system_type_id": 1,
                "floor_area_sq_m": 100,
                "growing_beds": 10,
                "created_at": 1,
                "updated_at": 1,
            }
        )


@pytest.fixture
def four_farms(farm_store):
    add_farms(farm_store)
    return farm_store


def ids(response):
    return [item["id"] for item in response.json()["items"]]


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        (ADMIN, [1, 2, 3, 4]),
        (MANAGER, [1, 2]),
        (OPERATOR, [3]),
        (MIXED, [2, 4]),
    ],
    ids=["admin", "manager", "operator", "mixed"],
)
def test_the_farm_list_holds_only_the_users_farms(client, four_farms, user, expected):
    act_as(user)

    response = client.get("/v1/farms")

    assert response.status_code == 200
    assert ids(response) == expected
    # The total counts only these farms too, so it reveals no others.
    assert response.json()["total"] == len(expected)


def test_filters_stay_inside_the_users_farms(client, four_farms):
    act_as(MANAGER)

    # Farms 1 and 3 are in city 1, but farm 3 isn't the manager's.
    response = client.get("/v1/farms", params={"city_id": 1})

    assert ids(response) == [1]
    assert response.json()["total"] == 1


@pytest.mark.parametrize(
    ("user", "farm_id"),
    [(MANAGER, 1), (OPERATOR, 3), (MIXED, 2), (MIXED, 4)],
)
def test_a_user_reads_a_farm_of_their_own(client, four_farms, user, farm_id):
    act_as(user)

    assert client.get(f"/v1/farms/{farm_id}").status_code == 200


@pytest.mark.parametrize(
    ("user", "farm_id"),
    [
        (MANAGER, 3),
        (OPERATOR, 4),  # the farm next to theirs
        (OPERATOR, 2),
        (MIXED, 1),
        (MIXED, 3),
    ],
)
def test_another_users_farm_looks_like_a_missing_one(client, four_farms, user, farm_id):
    act_as(user)

    response = client.get(f"/v1/farms/{farm_id}")
    missing = client.get("/v1/farms/99")

    assert response.status_code == missing.status_code == 404
    assert response.json()["error"]["code"] == missing.json()["error"]["code"]


@pytest.fixture
def farms_with_sensors(four_farms):
    """Farms 1..4, each with one sensor whose id is the farm's id."""
    for n in range(1, 5):
        four_farms.add_sensor(
            {
                "farm_id": n,
                "sensor_type_id": 1,
                "serial_number": f"S-{n}",
                "created_at": 1,
                "updated_at": 1,
            }
        )
    return four_farms


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        (ADMIN, [1, 2, 3, 4]),
        (MANAGER, [1, 2]),
        # Manager on farm 2, operator on farm 4:
        # operators see no sensors.
        (MIXED, [2]),
    ],
    ids=["admin", "manager", "mixed"],
)
def test_the_sensor_list_holds_only_sensors_of_managed_farms(
    client, farms_with_sensors, user, expected
):
    act_as(user)

    response = client.get("/v1/sensors")

    assert ids(response) == expected
    assert response.json()["total"] == len(expected)


@pytest.mark.parametrize(
    ("user", "farm_id"),
    [(MANAGER, 3), (MIXED, 4)],
)
def test_filtering_by_another_farm_finds_no_sensors(
    client, farms_with_sensors, user, farm_id
):
    act_as(user)

    response = client.get("/v1/sensors", params={"farm_id": farm_id})

    assert ids(response) == []
    assert response.json()["total"] == 0


@pytest.mark.parametrize(("user", "sensor_id"), [(MANAGER, 1), (MIXED, 2)])
def test_a_manager_reads_a_sensor_of_their_farm(
    client, farms_with_sensors, user, sensor_id
):
    act_as(user)

    assert client.get(f"/v1/sensors/{sensor_id}").status_code == 200


@pytest.mark.parametrize(
    ("user", "sensor_id"),
    [(MANAGER, 3), (MIXED, 4), (MIXED, 1)],
)
def test_a_sensor_outside_the_users_farms_looks_missing(
    client, farms_with_sensors, user, sensor_id
):
    act_as(user)

    response = client.get(f"/v1/sensors/{sensor_id}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.fixture
def harvests(client):
    """Farms 1..4, each with one harvest whose id is the farm's id."""
    store = FakeHarvestStore()
    store.farms = {n: _ref(n, f"Farm {n}") for n in range(1, 5)}
    for n in range(1, 5):
        store.put(farm_id=n)
    app.dependency_overrides[get_harvest_repository] = lambda: store
    return store


def new_harvest(farm_id):
    return {
        "farm_id": farm_id,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 12.5,
        "harvested_at": 1000,
    }


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        (ADMIN, [1, 2, 3, 4]),
        (MANAGER, [1, 2]),
        (OPERATOR, [3]),
        (MIXED, [2, 4]),
    ],
    ids=["admin", "manager", "operator", "mixed"],
)
def test_the_harvest_list_holds_only_the_users_farms(client, harvests, user, expected):
    act_as(user)

    response = client.get("/v1/harvests")

    assert sorted(ids(response)) == expected
    assert response.json()["total"] == len(expected)


@pytest.mark.parametrize(("user", "farm_id"), [(MANAGER, 3), (OPERATOR, 4)])
def test_filtering_harvests_by_another_farm_finds_none(client, harvests, user, farm_id):
    act_as(user)

    response = client.get("/v1/harvests", params={"farm_id": farm_id})

    assert ids(response) == []
    assert response.json()["total"] == 0


@pytest.mark.parametrize(
    ("user", "harvest_id"),
    [(MANAGER, 1), (OPERATOR, 3), (MIXED, 2), (MIXED, 4)],
)
def test_a_user_reads_a_harvest_of_their_farm(client, harvests, user, harvest_id):
    act_as(user)

    assert client.get(f"/v1/harvests/{harvest_id}").status_code == 200


@pytest.mark.parametrize(
    ("user", "harvest_id"),
    [(MANAGER, 3), (OPERATOR, 4), (OPERATOR, 2), (MIXED, 1), (MIXED, 3)],
)
@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_a_harvest_outside_the_users_farms_looks_missing(
    client, harvests, user, harvest_id, method
):
    act_as(user)

    response = client.request(
        method, f"/v1/harvests/{harvest_id}", json={"weight_kg": 1}
    )

    if user is MANAGER and method != "GET":
        # Managers can't write harvests at all,
        # so the role check refuses first.
        assert response.status_code == 403
    else:
        assert response.status_code == 404


def test_an_operator_logs_a_harvest_on_their_farm(client, harvests):
    act_as(OPERATOR)

    response = client.post("/v1/harvests", json=new_harvest(3))

    assert response.status_code == 201
    assert response.json()["farm"]["id"] == 3


@pytest.mark.parametrize("farm_id", [4, 2])  # the neighbour, then a stranger
def test_an_operator_cant_log_a_harvest_on_another_farm(client, harvests, farm_id):
    act_as(OPERATOR)

    response = client.post("/v1/harvests", json=new_harvest(farm_id))

    # Looks the same as a farm that doesn't exist.
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.farm_id"


def test_a_manager_on_a_farm_cant_log_harvests_there(client, harvests):
    act_as(MIXED)  # manager on farm 2, operator on farm 4

    response = client.post("/v1/harvests", json=new_harvest(2))

    assert response.status_code == 403


def test_an_operator_edits_and_deletes_a_harvest_of_their_farm(client, harvests):
    act_as(OPERATOR)

    edited = client.patch("/v1/harvests/3", json={"weight_kg": 20})
    deleted = client.delete("/v1/harvests/3")

    assert edited.status_code == 200
    assert edited.json()["weight_kg"] == 20
    assert deleted.status_code == 204


@pytest.mark.parametrize("farm_id", [4, 2])
def test_an_operator_cant_move_a_harvest_to_another_farm(client, harvests, farm_id):
    act_as(OPERATOR)

    response = client.patch("/v1/harvests/3", json={"farm_id": farm_id})

    assert response.status_code == 422
    assert harvests.harvests[3].farm_id == 3


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_a_harvest_seen_as_manager_cant_be_changed(client, harvests, method):
    act_as(MIXED)  # sees harvest 2 as manager of farm 2

    response = client.request(method, "/v1/harvests/2", json={"weight_kg": 1})

    assert response.status_code == 403
    assert harvests.harvests[2].is_deleted is False


def test_a_harvest_cant_be_moved_to_a_farm_seen_only_as_manager(client, harvests):
    act_as(MIXED)  # operator on farm 4, manager on farm 2

    response = client.patch("/v1/harvests/4", json={"farm_id": 2})

    assert response.status_code == 403
    assert harvests.harvests[4].farm_id == 4
