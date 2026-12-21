import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.data_access.harvests import HarvestRepository
from api.data_access.users import get_user_repository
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
from api.routers.auth import get_current_user
from api.tests.fake_user_store import PASSWORD, PASSWORD_HASH

TIMES = {"created_at": 1000, "updated_at": 1000}

FARM_DATA = {
    "name": "New Farm",
    "street_address": "Street 10",
    "city_id": 1,
    "latitude": 52.5,
    "longitude": 13.3,
    "infrastructure_type_id": 1,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 100,
    "growing_beds": 10,
}

SENSOR_DATA = {
    "farm_id": 1,
    "sensor_type_id": 1,
    "serial_number": "NEW-SENSOR",
}

CROP_DATA = {
    "name": "New Crop",
    "crop_category_id": 1,
    "description": "A new crop.",
}

HARVEST_DATA = {
    "farm_id": 1,
    "crop_id": 1,
    "quality_grade_id": 1,
    "weight_kg": "15.00",
    "harvested_at": 1000,
}


def seed_database(session):
    session.add_all(
        [
            City(
                id=1,
                name="Berlin",
                region="Berlin",
                country="Germany",
                **TIMES,
            ),
            InfrastructureType(
                id=1,
                name="Greenhouse",
                description="Greenhouse",
                **TIMES,
            ),
            GrowingSystemType(
                id=1,
                name="Hydroponics",
                description="Hydroponics",
                **TIMES,
            ),
            CropCategory(
                id=1,
                name="Herbs",
                description="Herbs",
                **TIMES,
            ),
            SensorType(
                id=1,
                name="Temperature",
                description="Temperature sensor",
                unit="C",
                normal_min=0,
                normal_max=50,
                **TIMES,
            ),
            QualityGrade(
                id=1,
                name="Grade A",
                description="Premium",
                **TIMES,
            ),
        ]
    )

    roles = ("admin", "manager", "operator")

    session.add_all(
        [
            Role(
                id=role_id,
                name=role,
                description=role,
                **TIMES,
            )
            for role_id, role in enumerate(roles, start=1)
        ]
    )

    session.add_all(
        [
            User(
                id=user_id,
                email=f"{role}@example.com",
                full_name=role.title(),
                password_hash=PASSWORD_HASH,
                **TIMES,
            )
            for user_id, role in enumerate((*roles, "unassigned"), start=1)
        ]
    )

    session.flush()

    session.add_all(
        [
            Farm(
                id=farm_id,
                **{
                    **FARM_DATA,
                    "name": f"Farm {farm_id}",
                },
                **TIMES,
            )
            for farm_id in (1, 2, 3)
        ]
    )

    session.add_all(
        [
            Crop(
                id=crop_id,
                name=name,
                crop_category_id=1,
                description="Crop.",
                **TIMES,
            )
            for crop_id, name in [(1, "Basil"), (2, "Kale")]
        ]
    )

    session.flush()

    session.add_all(
        [
            UserPermission(
                id=permission_id,
                user_id=user_id,
                role_id=role_id,
                farm_id=farm_id,
                **TIMES,
            )
            for permission_id, user_id, role_id, farm_id in [
                (1, 1, 1, None),
                (2, 2, 2, 1),
                (3, 2, 2, 3),
                (4, 3, 3, 1),
            ]
        ]
    )

    session.add_all(
        [
            Sensor(
                id=10 + farm_id,
                farm_id=farm_id,
                sensor_type_id=1,
                serial_number=f"SN-{farm_id}",
                **TIMES,
            )
            for farm_id in (1, 2, 3)
        ]
    )

    session.add_all(
        [
            Harvest(
                id=harvest_id,
                farm_id=farm_id,
                crop_id=1,
                quality_grade_id=1,
                weight_kg=10,
                harvested_at=harvest_id,
                **TIMES,
            )
            for harvest_id, farm_id in [
                (21, 1),
                (22, 2),
                (23, 3),
                (24, 1),
            ]
        ]
    )

    session.commit()


@pytest.fixture
def authorization_db(client):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    try:
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            seed_database(session)

        def session_override():
            with Session(engine) as session:
                yield session

        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_user_repository, None)
        app.dependency_overrides[get_session] = session_override

        yield engine

    finally:
        app.dependency_overrides.pop(get_session, None)
        engine.dispose()


def headers_for(client, role):
    response = client.post(
        "/v1/auth/login",
        data={
            "username": f"{role}@example.com",
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200, response.text

    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def database_snapshot(engine):
    """Read raw rows, including soft-deleted records."""
    with Session(engine) as session:
        return tuple(
            tuple(
                session.execute(
                    select(model.__table__).order_by(model.__table__.c.id)
                ).all()
            )
            for model in (Farm, Sensor, Crop, Harvest)
        )


# Expected statuses are ordered: admin, manager, operator.
OPERATIONS = [
    ("GET", "/v1/farms", None, (200, 200, 200)),
    ("GET", "/v1/farms/1", None, (200, 200, 200)),
    ("POST", "/v1/farms", FARM_DATA, (201, 403, 403)),
    (
        "PATCH",
        "/v1/farms/1",
        {"growing_beds": 15},
        (200, 403, 403),
    ),
    ("DELETE", "/v1/farms/1", None, (204, 403, 403)),
    ("GET", "/v1/sensors", None, (200, 200, 403)),
    ("GET", "/v1/sensors/11", None, (200, 200, 403)),
    ("POST", "/v1/sensors", SENSOR_DATA, (201, 403, 403)),
    (
        "PATCH",
        "/v1/sensors/11",
        {"serial_number": "UPDATED"},
        (200, 403, 403),
    ),
    ("DELETE", "/v1/sensors/11", None, (204, 403, 403)),
    ("GET", "/v1/crops", None, (200, 200, 200)),
    ("GET", "/v1/crops/1", None, (200, 200, 200)),
    ("POST", "/v1/crops", CROP_DATA, (201, 403, 403)),
    (
        "PATCH",
        "/v1/crops/2",
        {"name": "Updated Crop"},
        (200, 403, 403),
    ),
    ("DELETE", "/v1/crops/2", None, (204, 403, 403)),
    ("GET", "/v1/harvests", None, (200, 200, 200)),
    ("GET", "/v1/harvests/21", None, (200, 200, 200)),
    ("POST", "/v1/harvests", HARVEST_DATA, (201, 403, 201)),
    (
        "PATCH",
        "/v1/harvests/21",
        {"weight_kg": "20.00"},
        (200, 403, 200),
    ),
    ("DELETE", "/v1/harvests/21", None, (204, 403, 204)),
]

ROLE_INDEX = {"admin": 0, "manager": 1, "operator": 2}


@pytest.mark.parametrize("role", ROLE_INDEX)
@pytest.mark.parametrize(
    ("method", "path", "body", "statuses"),
    OPERATIONS,
    ids=[f"{method} {path}" for method, path, _, _ in OPERATIONS],
)
def test_permission_matrix(
    client,
    authorization_db,
    role,
    method,
    path,
    body,
    statuses,
):
    headers = headers_for(client, role)
    expected = statuses[ROLE_INDEX[role]]
    before = database_snapshot(authorization_db)

    response = client.request(
        method,
        path,
        json=body,
        headers=headers,
    )

    assert response.status_code == expected, response.text

    if expected == 403:
        assert response.json()["error"]["code"] == "forbidden"
        assert database_snapshot(authorization_db) == before


@pytest.mark.parametrize(
    ("role", "resource", "expected"),
    [
        ("admin", "farms", [1, 2, 3]),
        ("manager", "farms", [1, 3]),
        ("operator", "farms", [1]),
        ("admin", "sensors", [11, 12, 13]),
        ("manager", "sensors", [11, 13]),
        ("admin", "harvests", [21, 22, 23, 24]),
        ("manager", "harvests", [21, 23, 24]),
        ("operator", "harvests", [21, 24]),
        ("admin", "crops", [1, 2]),
        ("manager", "crops", [1, 2]),
        ("operator", "crops", [1, 2]),
    ],
)
def test_lists_only_contain_authorized_rows(
    client,
    authorization_db,
    role,
    resource,
    expected,
):
    response = client.get(
        f"/v1/{resource}",
        headers=headers_for(client, role),
    )

    assert response.status_code == 200, response.text

    page = response.json()

    assert sorted(item["id"] for item in page["items"]) == expected
    assert page["total"] == len(expected)


@pytest.mark.parametrize(
    ("role", "resource", "existing_id"),
    [
        ("manager", "farms", 2),
        ("operator", "farms", 2),
        ("manager", "sensors", 12),
        ("manager", "harvests", 22),
        ("operator", "harvests", 22),
    ],
)
def test_out_of_scope_resource_looks_missing(
    client,
    authorization_db,
    role,
    resource,
    existing_id,
):
    headers = headers_for(client, role)

    existing = client.get(
        f"/v1/{resource}/{existing_id}",
        headers=headers,
    )

    missing = client.get(
        f"/v1/{resource}/999999",
        headers=headers,
    )

    assert existing.status_code == 404
    assert missing.status_code == 404

    assert existing.json()["error"]["code"] == "not_found"
    assert missing.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    ("role", "resource", "params"),
    [
        ("manager", "farms", {"name": "Farm 2"}),
        ("operator", "farms", {"name": "Farm 2"}),
        ("manager", "sensors", {"farm_id": 2}),
        ("manager", "harvests", {"farm_id": 2}),
        ("operator", "harvests", {"farm_id": 2}),
    ],
)
def test_filters_cannot_escape_scope(
    client,
    authorization_db,
    role,
    resource,
    params,
):
    response = client.get(
        f"/v1/{resource}",
        params=params,
        headers=headers_for(client, role),
    )

    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


@pytest.mark.parametrize(
    ("role", "resource", "expected_id", "total"),
    [
        ("manager", "farms", 3, 2),
        ("manager", "sensors", 13, 2),
        ("manager", "harvests", 23, 3),
        ("operator", "harvests", 24, 2),
    ],
)
def test_scope_is_applied_before_pagination(
    client,
    authorization_db,
    role,
    resource,
    expected_id,
    total,
):
    params = {"limit": 1, "offset": 1}

    if resource == "harvests":
        params["sort"] = "harvested_at"

    response = client.get(
        f"/v1/{resource}",
        params=params,
        headers=headers_for(client, role),
    )

    assert response.status_code == 200, response.text

    page = response.json()
    assert page["total"] == total
    assert [item["id"] for item in page["items"]] == [expected_id]


@pytest.mark.parametrize(
    ("method", "path", "body", "expected_status"),
    [
        (
            "POST",
            "/v1/harvests",
            {**HARVEST_DATA, "farm_id": 2},
            422,
        ),
        (
            "POST",
            "/v1/harvests",
            {**HARVEST_DATA, "farm_id": 999999},
            422,
        ),
        (
            "PATCH",
            "/v1/harvests/21",
            {"farm_id": 2},
            422,
        ),
        (
            "PATCH",
            "/v1/harvests/21",
            {"farm_id": 999999},
            422,
        ),
        (
            "PATCH",
            "/v1/harvests/22",
            {"weight_kg": "99.00"},
            404,
        ),
        (
            "PATCH",
            "/v1/harvests/22",
            {"farm_id": 1},
            404,
        ),
        ("DELETE", "/v1/harvests/22", None, 404),
    ],
)
def test_operator_cannot_mutate_outside_scope(
    client,
    authorization_db,
    method,
    path,
    body,
    expected_status,
):
    headers = headers_for(client, "operator")
    before = database_snapshot(authorization_db)

    response = client.request(
        method,
        path,
        json=body,
        headers=headers,
    )

    assert response.status_code == expected_status, response.text

    error = response.json()["error"]

    if expected_status == 422:
        assert error == {
            "code": "unprocessable",
            "message": "Some referenced resources do not exist.",
            "details": [
                {
                    "field": "body.farm_id",
                    "message": "Farm does not exist.",
                }
            ],
        }
    else:
        assert error["code"] == "not_found"

    assert database_snapshot(authorization_db) == before


@pytest.mark.parametrize("role", ROLE_INDEX)
@pytest.mark.parametrize(
    "resource",
    [
        "cities",
        "crop-categories",
        "infrastructure-types",
        "growing-system-types",
        "quality-grades",
        "sensor-types",
    ],
)
def test_reference_permissions(
    client,
    authorization_db,
    role,
    resource,
):
    response = client.get(
        f"/v1/{resource}",
        headers=headers_for(client, role),
    )

    expected = 403 if role == "operator" and resource == "sensor-types" else 200

    assert response.status_code == expected, response.text


def test_operator_cannot_access_sensor_by_guessing_id(
    client,
    authorization_db,
):
    headers = headers_for(client, "operator")

    for sensor_id in (11, 12, 999999):
        response = client.get(
            f"/v1/sensors/{sensor_id}",
            headers=headers,
        )

        assert response.status_code == 403


def test_revoked_permission_is_effective_for_existing_token(
    client,
    authorization_db,
):
    headers = headers_for(client, "operator")

    response = client.get("/v1/harvests", headers=headers)
    assert response.status_code == 200

    with Session(authorization_db) as session:
        permission = session.get(UserPermission, 4)
        permission.is_deleted = True
        session.commit()

    response = client.get("/v1/harvests", headers=headers)

    assert response.status_code == 403


def test_deleted_role_no_longer_authorizes_existing_token(
    client,
    authorization_db,
):
    headers = headers_for(client, "manager")

    response = client.get("/v1/farms", headers=headers)
    assert response.status_code == 200

    with Session(authorization_db) as session:
        role = session.get(Role, 2)
        role.is_deleted = True
        session.commit()

    response = client.get("/v1/farms", headers=headers)

    assert response.status_code == 403


def test_authenticated_user_without_permissions_is_forbidden(
    client,
    authorization_db,
):
    response = client.get(
        "/v1/crops",
        headers=headers_for(client, "unassigned"),
    )

    assert response.status_code == 403


def test_refused_harvest_write_is_422(client, authorization_db, monkeypatch):
    monkeypatch.setattr(HarvestRepository, "add_harvest", lambda *a, **kw: None)

    response = client.post(
        "/v1/harvests",
        json=HARVEST_DATA,
        headers=headers_for(client, "admin"),
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.farm_id"
