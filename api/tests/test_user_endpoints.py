import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.config import get_database_settings, get_settings
from api.data_access.users import UserRepository
from api.db import get_session
from api.main import app
from api.models import (
    Base,
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Role,
    UserPermission,
)
from api.services.passwords import password_hash

PASSWORD = "GreenAnalytics2026!"
HASHED_PASSWORD = password_hash.hash(PASSWORD)

TIMES = {
    "created_at": 1000,
    "updated_at": 1000,
}


def make_farm(farm_id: int, *, deleted: bool = False) -> Farm:
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Green Street",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=deleted,
        **TIMES,
    )


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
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
                    Role(
                        id=1,
                        name="admin",
                        description="Admin",
                        **TIMES,
                    ),
                    Role(
                        id=2,
                        name="manager",
                        description="Manager",
                        **TIMES,
                    ),
                    Role(
                        id=3,
                        name="operator",
                        description="Operator",
                        **TIMES,
                    ),
                ]
            )
            session.flush()

            session.add_all(
                [
                    make_farm(1),
                    make_farm(2),
                    make_farm(3),
                    make_farm(4, deleted=True),
                ]
            )
            session.flush()

            repository = UserRepository(session)

            repository.create_user(
                email="admin@example.com",
                full_name="Admin User",
                password_hash=HASHED_PASSWORD,
                assignments=[(1, None)],
                now=1000,
            )

            repository.create_user(
                email="manager@example.com",
                full_name="Manager User",
                password_hash=HASHED_PASSWORD,
                assignments=[(2, 1)],
                now=1000,
            )

            repository.create_user(
                email="operator@example.com",
                full_name="Operator User",
                password_hash=HASHED_PASSWORD,
                assignments=[(3, 2)],
                now=1000,
            )

            session.commit()

        yield engine

    finally:
        engine.dispose()


@pytest.fixture
def user_client(engine, monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )
    monkeypatch.setenv(
        "API_JWT_SECRET",
        "test-secret-that-is-long-enough-for-hs256",
    )

    get_settings.cache_clear()
    get_database_settings.cache_clear()

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        get_database_settings.cache_clear()


def login(client, email):
    response = client.post(
        "/v1/auth/login",
        data={
            "username": email,
            "password": PASSWORD,
        },
    )

    assert response.status_code == 200

    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(user_client):
    return login(user_client, "admin@example.com")


def new_user_payload(email="new@example.com"):
    return {
        "email": email,
        "full_name": "New User",
        "password": PASSWORD,
        "permissions": [
            {"role": "manager", "farm_id": 1},
            {"role": "manager", "farm_id": 2},
            {"role": "operator", "farm_id": 3},
        ],
    }


def create_second_admin(client, headers):
    payload = new_user_payload("second.admin@example.com")
    payload["permissions"] = [
        {"role": "admin", "farm_id": None},
    ]

    response = client.post(
        "/v1/users",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 201

    return response.json()["id"]


# Read operations


def test_list_users(user_client, admin_headers):
    response = user_client.get(
        "/v1/users?limit=2&offset=1",
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [user["id"] for user in body["items"]] == [2, 3]

    for user in body["items"]:
        assert "password" not in user
        assert "password_hash" not in user


def test_get_user(user_client, admin_headers):
    response = user_client.get(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["email"] == "manager@example.com"
    assert body["permissions"] == [
        {"role": "manager", "farm_id": 1},
    ]
    assert "password" not in body
    assert "password_hash" not in body


def test_get_unknown_user(user_client, admin_headers):
    response = user_client.get(
        "/v1/users/999",
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_list_users_loads_assignments_in_bulk(user_client, admin_headers, engine):
    queries = []

    def record_query(conn, cursor, statement, parameters, context, executemany):
        if "from user_permissions" in statement.lower():
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", record_query)

    try:
        response = user_client.get(
            "/v1/users?limit=1",
            headers=admin_headers,
        )
        assert response.status_code == 200
        single_user_queries = len(queries)

        queries.clear()

        response = user_client.get(
            "/v1/users?limit=50",
            headers=admin_headers,
        )
        assert response.status_code == 200

        assert len(response.json()["items"]) == 3
        assert len(queries) == single_user_queries == 2

    finally:
        event.remove(engine, "before_cursor_execute", record_query)


# User creation


def test_create_user_with_different_roles(user_client, admin_headers):
    payload = new_user_payload("New@Example.com")

    response = user_client.post(
        "/v1/users",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 201

    body = response.json()
    user_id = body["id"]

    assert body["email"] == "new@example.com"
    assert len(body["permissions"]) == 3

    assert {(grant["role"], grant["farm_id"]) for grant in body["permissions"]} == {
        ("manager", 1),
        ("manager", 2),
        ("operator", 3),
    }

    assert "password" not in body
    assert "password_hash" not in body
    assert response.headers["Location"].endswith(f"/v1/users/{user_id}")

    headers = login(user_client, "new@example.com")

    response = user_client.get(
        "/v1/farms/1",
        headers=headers,
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "permissions",
    [
        [],
        [{"role": "manager", "farm_id": None}],
        [{"role": "operator", "farm_id": None}],
        [{"role": "admin", "farm_id": 1}],
        [{"role": "operator", "farm_id": 999}],
        [{"role": "operator", "farm_id": 4}],
        [
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 1},
        ],
        [
            {"role": "operator", "farm_id": 1},
            {"role": "operator", "farm_id": 2},
        ],
        [
            {"role": "admin", "farm_id": None},
            {"role": "manager", "farm_id": 1},
        ],
    ],
)
def test_create_rejects_invalid_assignments(user_client, admin_headers, permissions):
    payload = new_user_payload()
    payload["permissions"] = permissions

    response = user_client.post(
        "/v1/users",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_create_rejects_duplicate_email(user_client, admin_headers):
    payload = new_user_payload("MANAGER@EXAMPLE.COM")

    response = user_client.post(
        "/v1/users",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_invalid_password_does_not_appear_in_response(user_client, admin_headers):
    payload = new_user_payload()
    payload["password"] = "bad-secret"

    response = user_client.post(
        "/v1/users",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert payload["password"] not in response.text
    assert "password_hash" not in response.text


# Permission updates


def test_update_preserves_other_roles(user_client, admin_headers):
    created = user_client.post(
        "/v1/users",
        json=new_user_payload(),
        headers=admin_headers,
    )

    assert created.status_code == 201

    user_id = created.json()["id"]

    new_permissions = [
        {"role": "manager", "farm_id": 1},
        {"role": "operator", "farm_id": 2},
        {"role": "manager", "farm_id": 3},
    ]

    updated = user_client.patch(
        f"/v1/users/{user_id}",
        json={"permissions": new_permissions},
        headers=admin_headers,
    )

    assert updated.status_code == 200

    response = user_client.get(
        f"/v1/users/{user_id}",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert {
        (grant["role"], grant["farm_id"]) for grant in response.json()["permissions"]
    } == {
        ("manager", 1),
        ("operator", 2),
        ("manager", 3),
    }


def test_update_rejects_invalid_assignments(user_client, admin_headers):
    response = user_client.patch(
        "/v1/users/2",
        json={
            "permissions": [
                {"role": "manager", "farm_id": 1},
                {"role": "operator", "farm_id": 1},
            ]
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_update_unknown_user(user_client, admin_headers):
    response = user_client.patch(
        "/v1/users/999",
        json={
            "permissions": [
                {"role": "manager", "farm_id": 1},
            ]
        },
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_role_and_farm_changes_apply_to_existing_token(user_client, admin_headers):
    manager_headers = login(user_client, "manager@example.com")

    assert (
        user_client.get(
            "/v1/farms/1",
            headers=manager_headers,
        ).status_code
        == 200
    )

    assert (
        user_client.get(
            "/v1/sensors",
            headers=manager_headers,
        ).status_code
        == 200
    )

    response = user_client.patch(
        "/v1/users/2",
        json={
            "permissions": [
                {"role": "operator", "farm_id": 2},
            ]
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert (
        user_client.get(
            "/v1/farms/1",
            headers=manager_headers,
        ).status_code
        == 404
    )

    assert (
        user_client.get(
            "/v1/farms/2",
            headers=manager_headers,
        ).status_code
        == 200
    )

    assert (
        user_client.get(
            "/v1/sensors",
            headers=manager_headers,
        ).status_code
        == 403
    )


# User deactivation


def test_deactivated_user_cannot_login_or_use_old_token(user_client, admin_headers):
    manager_headers = login(user_client, "manager@example.com")

    response = user_client.delete(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    assert (
        user_client.get(
            "/v1/farms",
            headers=manager_headers,
        ).status_code
        == 401
    )

    login_response = user_client.post(
        "/v1/auth/login",
        data={
            "username": "manager@example.com",
            "password": PASSWORD,
        },
    )

    assert login_response.status_code == 401

    assert (
        user_client.get(
            "/v1/users/2",
            headers=admin_headers,
        ).status_code
        == 404
    )

    response = user_client.get(
        "/v1/users",
        headers=admin_headers,
    )

    assert response.json()["total"] == 2


def test_deactivated_email_remains_reserved(user_client, admin_headers):
    response = user_client.delete(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 204

    response = user_client.post(
        "/v1/users",
        json=new_user_payload("MANAGER@EXAMPLE.COM"),
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_deactivate_unknown_user(user_client, admin_headers):
    response = user_client.delete(
        "/v1/users/999",
        headers=admin_headers,
    )

    assert response.status_code == 404


# Administrator protection


def test_last_admin_cannot_deactivate_self(user_client, admin_headers):
    response = user_client.delete(
        "/v1/users/1",
        headers=admin_headers,
    )

    assert response.status_code == 409

    assert (
        user_client.get(
            "/v1/users",
            headers=admin_headers,
        ).status_code
        == 200
    )


def test_last_admin_cannot_change_own_role(user_client, admin_headers):
    response = user_client.patch(
        "/v1/users/1",
        json={
            "permissions": [
                {"role": "manager", "farm_id": 1},
            ]
        },
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_admin_can_deactivate_self_when_other_admin_exists(user_client, admin_headers):
    create_second_admin(user_client, admin_headers)

    response = user_client.delete(
        "/v1/users/1",
        headers=admin_headers,
    )

    assert response.status_code == 204

    assert (
        user_client.get(
            "/v1/users",
            headers=admin_headers,
        ).status_code
        == 401
    )

    second_headers = login(user_client, "second.admin@example.com")

    assert (
        user_client.get(
            "/v1/users",
            headers=second_headers,
        ).status_code
        == 200
    )


def test_admin_can_change_own_role_when_other_admin_exists(user_client, admin_headers):
    create_second_admin(user_client, admin_headers)

    response = user_client.patch(
        "/v1/users/1",
        json={
            "permissions": [
                {"role": "manager", "farm_id": 1},
            ]
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert (
        user_client.get(
            "/v1/users",
            headers=admin_headers,
        ).status_code
        == 403
    )

    assert (
        user_client.get(
            "/v1/farms/1",
            headers=admin_headers,
        ).status_code
        == 200
    )


# Authentication and authorization


USER_ENDPOINTS = [
    ("GET", "/v1/users"),
    ("POST", "/v1/users"),
    ("POST", "/v1/users/reactivate"),
    ("GET", "/v1/users/1"),
    ("PATCH", "/v1/users/1"),
    ("DELETE", "/v1/users/1"),
]


def request_body(method):
    if method == "POST":
        return new_user_payload()

    if method == "PATCH":
        return {
            "permissions": [
                {"role": "manager", "farm_id": 1},
            ]
        }

    return None


@pytest.mark.parametrize("method,path", USER_ENDPOINTS)
@pytest.mark.parametrize("role", ["manager", "operator"])
def test_non_admin_is_denied_on_every_user_endpoint(user_client, method, path, role):
    headers = login(user_client, f"{role}@example.com")

    response = user_client.request(
        method,
        path,
        json=request_body(method),
        headers=headers,
    )

    assert response.status_code == 403


@pytest.mark.parametrize("method,path", USER_ENDPOINTS)
def test_user_endpoints_require_authentication(user_client, method, path):
    response = user_client.request(
        method,
        path,
        json=request_body(method),
    )

    assert response.status_code == 401


# User reactivation


def test_reactivated_user_keeps_identity_and_receives_new_credentials(
    user_client,
    admin_headers,
    engine,
):
    email = "manager@example.com"
    new_password = "green farms grow fresh vegetables"

    old_headers = login(user_client, email)

    response = user_client.get(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 200
    original = response.json()

    with Session(engine) as session:
        old_permission_ids = set(
            session.scalars(
                select(UserPermission.id).where(UserPermission.user_id == 2)
            )
        )

    response = user_client.delete(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 204

    assert (
        user_client.get(
            "/v1/farms",
            headers=old_headers,
        ).status_code
        == 401
    )

    payload = {
        "email": "MANAGER@EXAMPLE.COM",
        "full_name": "Returning Manager",
        "password": new_password,
        "permissions": [
            {"role": "operator", "farm_id": 2},
        ],
    }

    response = user_client.post(
        "/v1/users/reactivate",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["id"] == original["id"]
    assert body["email"] == email
    assert body["full_name"] == "Returning Manager"
    assert body["created_at"] == original["created_at"]
    assert body["permissions"] == [
        {"role": "operator", "farm_id": 2},
    ]

    assert "password" not in body
    assert "password_hash" not in body
    assert "cred" not in body
    assert new_password not in response.text

    # The token issued before deactivation must remain invalid.
    assert (
        user_client.get(
            "/v1/farms",
            headers=old_headers,
        ).status_code
        == 401
    )

    # The previous password must no longer work.
    response = user_client.post(
        "/v1/auth/login",
        data={"username": email, "password": PASSWORD},
    )

    assert response.status_code == 401

    # The replacement password must allow authentication.
    response = user_client.post(
        "/v1/auth/login",
        data={"username": email, "password": new_password},
    )

    assert response.status_code == 200

    new_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    # Only the new farm assignment grants access.
    assert (
        user_client.get(
            "/v1/farms/2",
            headers=new_headers,
        ).status_code
        == 200
    )

    assert (
        user_client.get(
            "/v1/farms/1",
            headers=new_headers,
        ).status_code
        == 404
    )

    assert (
        user_client.get(
            "/v1/sensors",
            headers=new_headers,
        ).status_code
        == 403
    )

    # The user is visible in administrative lists again.
    response = user_client.get(
        "/v1/users",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 3

    # Old permission rows remain deleted.
    with Session(engine) as session:
        permissions = session.scalars(
            select(UserPermission)
            .where(UserPermission.user_id == 2)
            .execution_options(include_deleted=True)
        ).all()

        historical = [
            permission
            for permission in permissions
            if permission.id in old_permission_ids
        ]

        active = [permission for permission in permissions if not permission.is_deleted]

        assert len(historical) == len(old_permission_ids) == 1
        assert all(permission.is_deleted for permission in historical)
        assert len(active) == 1
        assert active[0].id not in old_permission_ids
        assert active[0].role_id == 3
        assert active[0].farm_id == 2


def test_reactivate_unknown_email_returns_404(user_client, admin_headers):
    response = user_client.post(
        "/v1/users/reactivate",
        json=new_user_payload("missing@example.com"),
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_reactivate_active_user_returns_409(user_client, admin_headers):
    response = user_client.post(
        "/v1/users/reactivate",
        json=new_user_payload("manager@example.com"),
        headers=admin_headers,
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "permissions",
    [
        [
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 1},
        ],
        [{"role": "operator", "farm_id": 999}],
        [{"role": "manager", "farm_id": 4}],
        [{"role": "admin", "farm_id": 1}],
    ],
)
def test_reactivation_rejects_invalid_permissions(
    user_client,
    admin_headers,
    permissions,
):
    response = user_client.delete(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 204

    payload = new_user_payload("manager@example.com")
    payload["permissions"] = permissions

    response = user_client.post(
        "/v1/users/reactivate",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 422

    # A rejected reactivation must leave the account deactivated.
    assert (
        user_client.get(
            "/v1/users/2",
            headers=admin_headers,
        ).status_code
        == 404
    )


def test_reactivation_rejects_invalid_password(
    user_client,
    admin_headers,
):
    response = user_client.delete(
        "/v1/users/2",
        headers=admin_headers,
    )

    assert response.status_code == 204

    payload = new_user_payload("manager@example.com")
    payload["password"] = "bad-secret"

    response = user_client.post(
        "/v1/users/reactivate",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert payload["password"] not in response.text

    assert (
        user_client.get(
            "/v1/users/2",
            headers=admin_headers,
        ).status_code
        == 404
    )
