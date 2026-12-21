from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api.data_access.users import UserRepository, get_user_repository
from api.exceptions import NotFoundError
from api.main import app
from api.models import (
    Base,
    City,
    Farm,
    GrowingSystemType,
    InfrastructureType,
    Role,
    User,
    UserPermission,
)
from api.routers.auth import get_current_user
from api.schemas.users import UserReactivate, UserUpdate
from api.services.passwords import password_hash
from api.services.users import UserService

TIMES = {"created_at": 1000, "updated_at": 1000}
PASSWORD = "correct-horse-battery-staple"
ADMIN, MANAGER, OPERATOR = 1, 2, 3  # role ids
ERIKA, LENA, OTO = 1, 2, 3  # user ids

NEW_USER = {
    "email": "nina@example.com",
    "full_name": "Nina",
    "password": PASSWORD,
    "assignments": [{"role": "manager", "farm_ids": [2, 1]}],
}
REACTIVATE = {
    "password": "a-brand-new-long-password",
    "assignments": [{"role": "operator", "farm_ids": [1]}],
}


def role(role_id, name):
    return Role(id=role_id, name=name, description=name, is_deleted=False, **TIMES)


def farm(farm_id, is_deleted=False):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        is_deleted=is_deleted,
        **TIMES,
    )


def user(user_id, name):
    return User(
        id=user_id,
        email=f"{name}@example.com",
        full_name=name.title(),
        password_hash="not-a-real-hash",
        is_deleted=False,
        **TIMES,
    )


def permission(user_id, role_id, farm_id):
    return UserPermission(
        user_id=user_id, role_id=role_id, farm_id=farm_id, is_deleted=False, **TIMES
    )


@pytest.fixture
def db(client: TestClient) -> Iterator[Engine]:
    """Erika is admin, Lena manages farm 1, Oto operates farm 2."""
    # TestClient runs requests in another thread, so the one shared
    # in-memory connection must be usable from there.
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                City(id=1, name="Berlin", region="Berlin", country="Germany", **TIMES),
                InfrastructureType(id=1, name="Greenhouse", description="-", **TIMES),
                GrowingSystemType(id=1, name="Hydroponics", description="-", **TIMES),
                role(ADMIN, "admin"),
                role(MANAGER, "manager"),
                role(OPERATOR, "operator"),
                user(ERIKA, "erika"),
                user(LENA, "lena"),
                user(OTO, "oto"),
            ]
        )
        session.flush()
        # Farm 3 is deleted, so the API must treat it as unknown.
        session.add_all([farm(1), farm(2), farm(3, is_deleted=True)])
        session.flush()
        session.add_all(
            [
                permission(ERIKA, ADMIN, None),
                permission(LENA, MANAGER, 1),
                permission(OTO, OPERATOR, 2),
            ]
        )
        session.commit()

    def repository() -> Iterator[UserRepository]:
        with Session(engine) as session:
            yield UserRepository(session)

    app.dependency_overrides[get_user_repository] = repository
    yield engine
    engine.dispose()


def act_as(user_id: int) -> None:
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=user_id, email=f"user{user_id}@example.com"
    )


def create_user(client: TestClient, **overrides):
    return client.post("/v1/users", json={**NEW_USER, **overrides})


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def stored_user(engine: Engine, user_id: int) -> User:
    with Session(engine) as session:
        return session.scalar(
            select(User)
            .where(User.id == user_id)
            .execution_options(include_deleted=True)
        )


def permission_rows(engine: Engine, user_id: int) -> set[tuple]:
    """Every grant row of the user, deleted ones included."""
    with Session(engine) as session:
        rows = session.scalars(
            select(UserPermission)
            .where(UserPermission.user_id == user_id)
            .execution_options(include_deleted=True)
        )
        return {(r.role_id, r.farm_id, r.is_deleted) for r in rows}


# Create


def test_create_returns_201_with_location_and_sorted_assignments(client, db):
    response = create_user(client, email="Nina@Example.COM")

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/users/4")
    body = response.json()
    assert body["email"] == "nina@example.com"
    assert body["assignments"] == [{"role": "manager", "farm_ids": [1, 2]}]
    assert body["created_at"] == body["updated_at"]


def test_create_stores_only_an_argon2_hash(client, db):
    create_user(client)

    stored = stored_user(db, 4).password_hash
    assert stored.startswith("$argon2id$")
    assert password_hash.verify(PASSWORD, stored)


def test_create_an_admin_gives_one_grant_without_a_farm(client, db):
    response = create_user(client, assignments=[{"role": "admin"}])

    assert response.json()["assignments"] == [{"role": "admin", "farm_ids": []}]
    assert permission_rows(db, 4) == {(ADMIN, None, False)}


def test_create_with_an_active_users_email_is_409(client, db):
    response = create_user(client, email="lena@example.com")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert error_fields(response) == {"body.email"}


def test_create_with_a_deactivated_users_email_points_to_reactivate(client, db):
    client.delete(f"/v1/users/{LENA}")

    response = create_user(client, email="lena@example.com")

    assert response.status_code == 409
    assert "Reactivate" in response.json()["error"]["message"]


def test_create_with_unknown_or_deleted_farms_is_422(client, db):
    response = create_user(
        client, assignments=[{"role": "manager", "farm_ids": [1, 3, 99]}]
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"
    assert response.json()["error"]["message"] == "Farms 3, 99 do not exist."
    assert permission_rows(db, 4) == set()


@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "too-short"},
        {"email": "not-an-email"},
        {"assignments": []},
        {"assignments": [{"role": "operator", "farm_ids": [1, 2]}]},
        {"assignments": [{"role": "admin"}, {"role": "manager", "farm_ids": [1]}]},
        {"password_hash": "x"},
    ],
)
def test_create_rejects_invalid_bodies(client, db, overrides):
    response = create_user(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# Read


def test_get_returns_the_user_with_assignments(client, db):
    response = client.get(f"/v1/users/{LENA}")

    assert response.status_code == 200
    assert response.json()["email"] == "lena@example.com"
    assert response.json()["assignments"] == [{"role": "manager", "farm_ids": [1]}]


@pytest.mark.parametrize("user_id", [42, OTO])
def test_get_missing_or_deactivated_user_is_404(client, db, user_id):
    client.delete(f"/v1/users/{OTO}")

    response = client.get(f"/v1/users/{user_id}")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == f"User {user_id} does not exist."


def test_list_shows_active_users_or_deactivated_ones(client, db):
    client.delete(f"/v1/users/{OTO}")

    def ids(**params):
        body = client.get("/v1/users", params=params).json()
        return [user["id"] for user in body["items"]], body["total"]

    assert ids() == ([ERIKA, LENA], 2)
    assert ids(deactivated=True) == ([OTO], 1)
    assert ids(limit=1, offset=1) == ([LENA], 2)
    deactivated = client.get("/v1/users", params={"deactivated": True}).json()
    assert deactivated["items"][0]["assignments"] == []


# Update


def test_patch_replaces_assignments_and_soft_deletes_the_old_ones(client, db):
    response = client.patch(
        f"/v1/users/{LENA}",
        json={"assignments": [{"role": "operator", "farm_ids": [2]}]},
    )

    assert response.status_code == 200
    assert response.json()["assignments"] == [{"role": "operator", "farm_ids": [2]}]
    assert permission_rows(db, LENA) == {(MANAGER, 1, True), (OPERATOR, 2, False)}


def test_patch_with_the_same_assignments_keeps_the_row(client, db):
    client.patch(
        f"/v1/users/{LENA}",
        json={"assignments": [{"role": "manager", "farm_ids": [1]}]},
    )

    assert permission_rows(db, LENA) == {(MANAGER, 1, False)}


def test_patch_full_name_only_keeps_assignments(client, db):
    response = client.patch(f"/v1/users/{LENA}", json={"full_name": "  Lena M  "})

    assert response.status_code == 200
    assert response.json()["full_name"] == "Lena M"
    assert response.json()["assignments"] == [{"role": "manager", "farm_ids": [1]}]
    assert response.json()["updated_at"] > 1000


def test_patch_missing_user_is_404(client, db):
    assert client.patch("/v1/users/42", json={"full_name": "X"}).status_code == 404


# The last admin


def test_the_last_admin_cannot_drop_the_admin_role(client, db):
    response = client.patch(
        f"/v1/users/{ERIKA}",
        json={"assignments": [{"role": "manager", "farm_ids": [1]}]},
    )

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "User 1 is the last active admin."
    assert permission_rows(db, ERIKA) == {(ADMIN, None, False)}


def test_the_last_admin_cannot_be_deactivated(client, db):
    response = client.delete(f"/v1/users/{ERIKA}")

    assert response.status_code == 409
    assert stored_user(db, ERIKA).is_deleted is False


def test_an_admin_can_step_down_when_another_admin_exists(client, db):
    create_user(client, assignments=[{"role": "admin"}])

    response = client.delete(f"/v1/users/{ERIKA}")

    assert response.status_code == 204
    assert permission_rows(db, 4) == {(ADMIN, None, False)}


# Deactivate


def test_delete_deactivates_the_user_and_their_assignments(client, db):
    response = client.delete(f"/v1/users/{LENA}")

    assert response.status_code == 204
    assert response.content == b""
    assert stored_user(db, LENA).is_deleted is True
    assert permission_rows(db, LENA) == {(MANAGER, 1, True)}


def test_a_deactivated_user_can_no_longer_be_found_for_login(client, db):
    client.delete(f"/v1/users/{LENA}")

    with Session(db) as session:
        assert UserRepository(session).find_user_by_email("lena@example.com") is None


def test_delete_missing_user_is_404(client, db):
    assert client.delete("/v1/users/42").status_code == 404


# Reactivate


def test_reactivate_brings_the_user_back_with_new_password_and_roles(client, db):
    client.delete(f"/v1/users/{OTO}")

    response = client.post(f"/v1/users/{OTO}/reactivate", json=REACTIVATE)

    assert response.status_code == 200
    assert response.json()["assignments"] == [{"role": "operator", "farm_ids": [1]}]
    stored = stored_user(db, OTO)
    assert stored.is_deleted is False
    assert password_hash.verify(REACTIVATE["password"], stored.password_hash)
    assert permission_rows(db, OTO) == {(OPERATOR, 2, True), (OPERATOR, 1, False)}


def test_reactivate_an_active_user_is_409(client, db):
    response = client.post(f"/v1/users/{OTO}/reactivate", json=REACTIVATE)

    assert response.status_code == 409


def test_reactivate_a_missing_user_is_404(client, db):
    assert client.post("/v1/users/42/reactivate", json=REACTIVATE).status_code == 404


def test_reactivate_with_an_unknown_farm_is_422(client, db):
    client.delete(f"/v1/users/{OTO}")
    body = {**REACTIVATE, "assignments": [{"role": "operator", "farm_ids": [99]}]}

    response = client.post(f"/v1/users/{OTO}/reactivate", json=body)

    assert response.status_code == 422
    assert stored_user(db, OTO).is_deleted is True


# Security

REQUESTS = [
    ("GET", "/v1/users", None),
    ("GET", "/v1/users/1", None),
    ("POST", "/v1/users", NEW_USER),
    ("PATCH", "/v1/users/1", {"full_name": "X"}),
    ("DELETE", "/v1/users/1", None),
    ("POST", "/v1/users/1/reactivate", REACTIVATE),
]


@pytest.mark.parametrize("user_id", [LENA, OTO])
@pytest.mark.parametrize(("method", "url", "body"), REQUESTS)
def test_managers_and_operators_are_refused(client, db, user_id, method, url, body):
    act_as(user_id)

    response = client.request(method, url, json=body)

    assert response.status_code == 403
    assert stored_user(db, ERIKA).is_deleted is False


def test_no_response_contains_a_password_or_its_hash(client, db):
    responses = [
        create_user(client),
        client.get("/v1/users/4"),
        client.get("/v1/users"),
        client.patch("/v1/users/4", json={"full_name": "Nina N"}),
    ]
    client.delete(f"/v1/users/{OTO}")
    responses.append(client.post(f"/v1/users/{OTO}/reactivate", json=REACTIVATE))

    for response in responses:
        assert response.status_code in (200, 201)
        assert "password" not in response.text
        assert "$argon2" not in response.text


def test_repository_writes_ignore_missing_users(db):
    with Session(db) as session:
        repository = UserRepository(session)
        assert repository.update_user(42, {}, None, 2000) is None
        repository.deactivate_user(42, 2000)
        assert repository.reactivate_user(42, "hash", (), 2000) is None
        assert repository.reactivate_user(LENA, "hash", (), 2000) is None


# A user who vanishes between the check and the write


def vanishing_store() -> MagicMock:
    store = MagicMock()
    store.get_user.return_value = SimpleNamespace(id=LENA)
    store.get_user_any_state.return_value = SimpleNamespace(is_deleted=True)
    store.existing_farm_ids.return_value = {1}
    store.update_user.return_value = None
    store.reactivate_user.return_value = None
    return store


def test_update_is_404_when_the_user_vanishes_mid_request():
    with pytest.raises(NotFoundError):
        UserService(vanishing_store()).update_user(LENA, UserUpdate(full_name="X"))


def test_reactivate_is_404_when_the_user_vanishes_mid_request():
    data = UserReactivate.model_validate(REACTIVATE)

    with pytest.raises(NotFoundError):
        UserService(vanishing_store()).reactivate_user(OTO, data)


def test_list_loads_the_assignments_of_a_page_in_one_query(client, db):
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(db, "before_cursor_execute", record)
    client.get("/v1/users")
    event.remove(db, "before_cursor_execute", record)

    # One query checks the caller's own permissions, one loads the page.
    assert sum("user_permissions" in s for s in statements) == 2
