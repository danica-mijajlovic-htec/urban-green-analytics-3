"""The permission matrix, end to end, through the real repositories.

Every request goes through HTTP and the real farm scoping against an
in-memory SQLite database, so a missing WHERE clause fails a test here.
Farms 35, 36 and 37 each have one sensor and one harvest, numbered after
the farm: sensor 350 and harvest 3501 are on farm 35.
"""

from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.authorization import Principal
from api.db import get_session
from api.main import app
from api.models import (
    Base,
    City,
    Crop,
    CropCategory,
    Farm,
    GrowingSystemType,
    Harvest,
    InfrastructureType,
    QualityGrade,
    Role,
    Sensor,
    SensorType,
    User,
    UserPermission,
)
from api.routers.auth import LOGIN_PATH, get_current_user
from api.services.passwords import password_hash

FARMS = (35, 36, 37)
PASSWORD = "urbangreen"
PASSWORD_HASH = password_hash.hash(PASSWORD)
TIMES = {"created_at": 1000, "updated_at": 1000, "is_deleted": False}

USERS = {
    "admin": Principal.from_permissions(1, [(None, "admin")]),
    "manager": Principal.from_permissions(2, [(35, "manager"), (36, "manager")]),
    "operator": Principal.from_permissions(3, [(35, "operator")]),
    # Several roles on several farms: reads 35, writes harvests on 37.
    "mira": Principal.from_permissions(4, [(35, "manager"), (37, "operator")]),
}


def sensor_on(farm_id: int) -> int:
    return farm_id * 10


def harvest_on(farm_id: int) -> int:
    return farm_id * 100 + 1


def rows() -> list:
    named = {"description": "Test.", **TIMES}
    data = [
        City(id=1, name="Belgrade", region="Central", country="Serbia", **TIMES),
        InfrastructureType(id=1, name="Greenhouse", **named),
        GrowingSystemType(id=1, name="Hydroponic", **named),
        SensorType(
            id=1,
            name="Temperature",
            unit="C",
            normal_min=Decimal("10"),
            normal_max=Decimal("30"),
            **named,
        ),
        CropCategory(id=1, name="Herbs", **named),
        Crop(id=1, name="Basil", crop_category_id=1, **named),
        QualityGrade(id=1, name="Grade A", **named),
        Role(id=3, name="operator", **named),
        User(
            id=3,
            email="lena@example.com",
            full_name="Lena",
            password_hash=PASSWORD_HASH,
            **TIMES,
        ),
        UserPermission(id=1, user_id=3, farm_id=35, role_id=3, **TIMES),
    ]
    for farm_id in FARMS:
        data += [
            Farm(
                id=farm_id,
                name=f"UG Farm {farm_id:03}",
                street_address="1 Green Street",
                city_id=1,
                latitude=Decimal("44.8"),
                longitude=Decimal("20.4"),
                infrastructure_type_id=1,
                growing_system_type_id=1,
                floor_area_sq_m=100,
                growing_beds=10,
                **TIMES,
            ),
            Sensor(
                id=sensor_on(farm_id),
                farm_id=farm_id,
                sensor_type_id=1,
                serial_number=f"S-{farm_id}",
                **TIMES,
            ),
            Harvest(
                id=harvest_on(farm_id),
                farm_id=farm_id,
                crop_id=1,
                quality_grade_id=1,
                weight_kg=Decimal("10"),
                harvested_at=100,
                **TIMES,
            ),
        ]
    return data


@pytest.fixture
def database(client):
    # Routes run in a worker thread, so let SQLite share it.
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(rows())
        session.commit()

    def session_for_request():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_for_request
    yield engine
    engine.dispose()


@pytest.fixture
def as_user(client, database):
    """Sign in as one of USERS; returns the client for chaining."""

    def sign_in(name: str):
        app.dependency_overrides[get_current_user] = lambda: USERS[name]
        return client

    return sign_in


def test_the_admin_sees_every_farm_through_the_real_repository(as_user):
    response = as_user("admin").get("/v1/farms")

    assert response.status_code == 200
    assert response.json()["total"] == 3


def test_the_test_data_loads_with_its_references(as_user):
    response = as_user("admin").get(f"/v1/harvests/{harvest_on(35)}")

    assert response.status_code == 200
    assert response.json()["farm"]["id"] == 35


# What each user may read and where they may write harvests.
VISIBLE = {
    "admin": [35, 36, 37],
    "manager": [35, 36],
    "operator": [35],
    "mira": [35, 37],
}
SEES_SENSORS = {"admin": [35, 36, 37], "manager": [35, 36], "mira": [35]}
WRITES_HARVESTS = {"admin": [35, 36, 37], "operator": [35], "mira": [37]}
NOT_ADMIN = ["manager", "operator", "mira"]


def ids(response) -> list[int]:
    return sorted(item["id"] for item in response.json()["items"])


# Farms: admin full, others read their farms


@pytest.mark.parametrize("user", USERS)
def test_the_farm_list_and_total_hold_only_visible_farms(as_user, user):
    response = as_user(user).get("/v1/farms")

    assert ids(response) == VISIBLE[user]
    assert response.json()["total"] == len(VISIBLE[user])


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_a_farm_is_found_only_when_visible(as_user, user, farm_id):
    expected = 200 if farm_id in VISIBLE[user] else 404

    assert as_user(user).get(f"/v1/farms/{farm_id}").status_code == expected


@pytest.mark.parametrize("user", NOT_ADMIN)
@pytest.mark.parametrize(
    ("method", "url"),
    [("POST", "/v1/farms"), ("PATCH", "/v1/farms/35"), ("DELETE", "/v1/farms/35")],
)
def test_only_the_admin_writes_farms(as_user, user, method, url):
    assert as_user(user).request(method, url, json={}).status_code == 403


def test_the_admin_deletes_a_farm(as_user):
    assert as_user("admin").delete("/v1/farms/37").status_code == 204


# Sensors: admin full, managers read, operators nothing


@pytest.mark.parametrize("user", SEES_SENSORS)
def test_the_sensor_list_holds_only_sensors_on_visible_farms(as_user, user):
    response = as_user(user).get("/v1/sensors")

    assert ids(response) == [sensor_on(f) for f in SEES_SENSORS[user]]
    assert response.json()["total"] == len(SEES_SENSORS[user])


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_a_sensor_is_found_only_on_a_visible_farm(as_user, user, farm_id):
    if user == "operator":
        expected = 403
    else:
        expected = 200 if farm_id in SEES_SENSORS[user] else 404
    url = f"/v1/sensors/{sensor_on(farm_id)}"

    assert as_user(user).get(url).status_code == expected


@pytest.mark.parametrize(
    "url", ["/v1/sensors", "/v1/sensors?farm_id=35", "/v1/sensors/350"]
)
def test_an_operator_gets_no_sensor_data_even_on_their_farm(as_user, url):
    assert as_user("operator").get(url).status_code == 403


def test_a_sensor_filter_outside_the_scope_looks_like_an_unknown_farm(as_user):
    other = as_user("manager").get("/v1/sensors?farm_id=37").json()
    unknown = as_user("manager").get("/v1/sensors?farm_id=999").json()

    assert (other["items"], other["total"]) == ([], 0)
    assert (unknown["items"], unknown["total"]) == ([], 0)


@pytest.mark.parametrize("user", NOT_ADMIN)
@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("POST", "/v1/sensors"),
        ("PATCH", "/v1/sensors/350"),
        ("DELETE", "/v1/sensors/350"),
    ],
)
def test_only_the_admin_writes_sensors(as_user, user, method, url):
    assert as_user(user).request(method, url, json={}).status_code == 403


def test_the_admin_deletes_a_sensor(as_user):
    assert as_user("admin").delete("/v1/sensors/370").status_code == 204


# Crops: everyone reads, only the admin writes


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("url", ["/v1/crops", "/v1/crops/1"])
def test_everyone_reads_crops(as_user, user, url):
    assert as_user(user).get(url).status_code == 200


@pytest.mark.parametrize("user", NOT_ADMIN)
@pytest.mark.parametrize(
    ("method", "url"),
    [("POST", "/v1/crops"), ("PATCH", "/v1/crops/1"), ("DELETE", "/v1/crops/1")],
)
def test_only_the_admin_writes_crops(as_user, user, method, url):
    assert as_user(user).request(method, url, json={}).status_code == 403


def test_the_admin_deletes_a_crop(as_user):
    assert as_user("admin").delete("/v1/crops/1").status_code == 204


# Reference values: everyone reads every list

FARM_RESOURCES = {"auth", "farms", "sensors", "crops", "harvests"}
REFERENCE_LISTS = sorted(
    path
    for path in app.openapi()["paths"]
    if path.startswith("/v1/")
    and "{" not in path
    and path.split("/")[2] not in FARM_RESOURCES
)


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("url", REFERENCE_LISTS)
def test_everyone_reads_every_reference_list(as_user, user, url):
    assert as_user(user).get(url).status_code == 200


def test_the_reference_lists_were_found():
    assert "/v1/sensor-types" in REFERENCE_LISTS
    assert "/v1/cities" in REFERENCE_LISTS


# Harvests: admin full, managers read, operators their farm


@pytest.mark.parametrize("user", USERS)
def test_the_harvest_list_and_total_hold_only_visible_farms(as_user, user):
    response = as_user(user).get("/v1/harvests")

    assert ids(response) == [harvest_on(f) for f in VISIBLE[user]]
    assert response.json()["total"] == len(VISIBLE[user])


@pytest.mark.parametrize(("user", "farm_id"), [("operator", 36), ("manager", 37)])
def test_a_harvest_filter_on_a_neighbour_looks_like_an_unknown_farm(
    as_user, user, farm_id
):
    other = as_user(user).get(f"/v1/harvests?farm_id={farm_id}").json()
    unknown = as_user(user).get("/v1/harvests?farm_id=999").json()

    assert (other["items"], other["total"]) == ([], 0)
    assert (unknown["items"], unknown["total"]) == ([], 0)


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_a_harvest_is_found_only_on_a_visible_farm(as_user, user, farm_id):
    expected = 200 if farm_id in VISIBLE[user] else 404
    url = f"/v1/harvests/{harvest_on(farm_id)}"

    assert as_user(user).get(url).status_code == expected


def write_status(user: str, farm_id: int, allowed: int, hidden: int) -> int:
    """403 for a role that never writes harvests or a farm the user only
    reads, `hidden` for a farm they can't see, `allowed` otherwise."""
    if user == "manager":
        return 403
    if farm_id in WRITES_HARVESTS[user]:
        return allowed
    if farm_id in VISIBLE[user]:
        return 403
    return hidden


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_changing_a_harvest(as_user, user, farm_id):
    url = f"/v1/harvests/{harvest_on(farm_id)}"

    response = as_user(user).patch(url, json={"weight_kg": 12})

    assert response.status_code == write_status(user, farm_id, 200, 404)


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_deleting_a_harvest(as_user, user, farm_id):
    url = f"/v1/harvests/{harvest_on(farm_id)}"

    response = as_user(user).delete(url)

    assert response.status_code == write_status(user, farm_id, 204, 404)


@pytest.mark.parametrize("user", USERS)
@pytest.mark.parametrize("farm_id", FARMS)
def test_logging_a_harvest(as_user, user, farm_id):
    body = {
        "farm_id": farm_id,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 10,
        "harvested_at": 100,
    }

    response = as_user(user).post("/v1/harvests", json=body)

    assert response.status_code == write_status(user, farm_id, 201, 422)


def test_an_operator_cannot_move_a_harvest_to_another_farm(as_user):
    url = f"/v1/harvests/{harvest_on(35)}"

    response = as_user("operator").patch(url, json={"farm_id": 36})

    assert response.status_code == 422


# One real login, to show roles come from the database


def test_a_real_operator_login_gets_the_operator_scope(client, database):
    app.dependency_overrides.pop(get_current_user, None)
    login = client.post(
        LOGIN_PATH, data={"username": "lena@example.com", "password": PASSWORD}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert ids(client.get("/v1/farms", headers=headers)) == [35]
    assert client.get("/v1/sensors", headers=headers).status_code == 403


@pytest.mark.parametrize(("model", "row_id"), [(UserPermission, 1), (Role, 3)])
def test_a_deleted_permission_or_role_stops_granting_access(
    client, database, model, row_id
):
    with Session(database) as session:
        session.get(model, row_id).is_deleted = True
        session.commit()
    app.dependency_overrides.pop(get_current_user, None)
    login = client.post(
        LOGIN_PATH, data={"username": "lena@example.com", "password": PASSWORD}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/v1/farms", headers=headers).status_code == 403


# Every table with a farm column is either kept to the caller's farms by
# its repository or deliberately exempt. A new one fails here until
# someone decides which, so forgetting fails closed.
SCOPED_TABLES = {"sensors", "harvests"}
EXEMPT_TABLES = {"user_permissions"}  # only read to build the caller's rights


def test_every_table_with_a_farm_is_scoped_or_exempt():
    with_farm = {
        table.name for table in Base.metadata.sorted_tables if "farm_id" in table.c
    }

    assert with_farm == SCOPED_TABLES | EXEMPT_TABLES


@pytest.mark.parametrize(("target", "expected"), [(37, 200), (35, 403), (36, 422)])
def test_a_harvest_moves_only_to_a_farm_the_caller_writes(as_user, target, expected):
    url = f"/v1/harvests/{harvest_on(37)}"

    response = as_user("mira").patch(url, json={"farm_id": target})

    assert response.status_code == expected
