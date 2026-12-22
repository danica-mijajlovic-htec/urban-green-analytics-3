from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.exceptions import ForbiddenError
from api.models import User, UserPermission
from api.services.passwords import password_hash
from api.services.users import UserService
from api.tests import test_authorization_endpoints as base

authorization_db = base.authorization_db

NEW_USER = {
    "email": "new@example.com",
    "full_name": "New User",
    "password": "secret-pass-1",
    "assignments": [{"role": "operator", "farm_id": 1}],
}
RESTORE = {
    "password": "secret-pass-2",
    "assignments": [{"role": "manager", "farm_id": 2}],
}


@pytest.fixture
def admin(client, authorization_db):
    return base.headers_for(client, "admin")


def login(client, email, password):
    return client.post("/v1/auth/login", data={"username": email, "password": password})


def test_create_and_view_user(client, admin, authorization_db):
    body = {**NEW_USER, "email": "New@Example.com"}
    created = client.post("/v1/users", json=body, headers=admin)

    assert created.status_code == 201, created.text
    user = created.json()
    assert user["email"] == "new@example.com"
    assert user["assignments"] == [{"role": "operator", "farm_id": 1}]
    assert not {"password", "password_hash"} & user.keys()
    assert created.headers["Location"].endswith(f"/v1/users/{user['id']}")
    assert client.get(f"/v1/users/{user['id']}", headers=admin).json() == user
    assert login(client, "NEW@example.com", "secret-pass-1").status_code == 200

    with Session(authorization_db) as session:
        stored = session.get(User, user["id"]).password_hash
    assert password_hash.verify("secret-pass-1", stored)

    again = client.post("/v1/users", json=NEW_USER, headers=admin)
    assert again.status_code == 409


def test_user_can_have_different_roles_on_different_farms(
    client, admin, authorization_db
):
    body = {
        **NEW_USER,
        "assignments": [
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 2},
        ],
    }

    created = client.post("/v1/users", json=body, headers=admin)
    assert created.status_code == 201, created.text

    user_id = created.json()["id"]
    expected = [
        {"role": "manager", "farm_id": 1},
        {"role": "operator", "farm_id": 2},
    ]
    assert created.json()["assignments"] == expected

    updated = client.patch(
        f"/v1/users/{user_id}",
        json={"assignments": list(reversed(expected))},
        headers=admin,
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["assignments"] == expected

    with Session(authorization_db) as session:
        grants = session.scalars(
            select(UserPermission).where(
                UserPermission.user_id == user_id,
                UserPermission.is_deleted.is_(False),
            )
        ).all()

        assert {(grant.role_id, grant.farm_id) for grant in grants} == {
            (2, 1),
            (3, 2),
        }


@pytest.mark.parametrize(
    "change",
    [
        {"assignments": [{"role": "admin", "farm_id": 1}]},
        {
            "assignments": [
                {"role": "admin", "farm_id": None},
                {"role": "manager", "farm_id": 1},
            ]
        },
        {"assignments": []},
        {
            "assignments": [
                {"role": "operator", "farm_id": 1},
                {"role": "operator", "farm_id": 2},
            ]
        },
        {
            "assignments": [
                {"role": "manager", "farm_id": 1},
                {"role": "operator", "farm_id": 1},
            ]
        },
        {"assignments": [{"role": "manager", "farm_id": None}]},
        {"assignments": [{"role": "operator", "farm_id": None}]},
        {"assignments": [{"role": "manager", "farm_id": 999}]},
        {"assignments": [{"role": "boss", "farm_id": 1}]},
        {"password": "short"},
        {"email": "not-an-email"},
        {"is_deleted": True},
    ],
)
def test_invalid_user_is_rejected(client, admin, change):
    response = client.post("/v1/users", json={**NEW_USER, **change}, headers=admin)

    assert response.status_code == 422, response.text
    assert "secret-pass-1" not in response.text
    assert client.get("/v1/users", headers=admin).json()["total"] == 4


def test_deleted_farm_cannot_be_assigned(client, admin):
    assert client.delete("/v1/farms/2", headers=admin).status_code == 204

    body = {
        **NEW_USER,
        "assignments": [{"role": "operator", "farm_id": 2}],
    }

    assert client.post("/v1/users", json=body, headers=admin).status_code == 422


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({}, [1, 2, 3, 4]),
        ({"role": "manager"}, [2]),
        ({"farm_id": 1}, [2, 3]),
        ({"role": "operator", "farm_id": 3}, []),
    ],
)
def test_list_filters(client, admin, params, expected):
    page = client.get("/v1/users", params=params, headers=admin).json()

    assert [user["id"] for user in page["items"]] == expected
    assert page["total"] == len(expected)


def test_role_and_farm_changes_apply_to_next_request(client, admin, authorization_db):
    operator = base.headers_for(client, "operator")
    assert client.get("/v1/sensors", headers=operator).status_code == 403

    change = {"assignments": [{"role": "manager", "farm_id": 2}]}
    response = client.patch("/v1/users/3", json=change, headers=admin)

    assert response.status_code == 200, response.text
    sensors = client.get("/v1/sensors", headers=operator).json()
    assert [sensor["id"] for sensor in sensors["items"]] == [12]

    with Session(authorization_db) as session:
        old = session.scalar(
            select(UserPermission)
            .where(UserPermission.id == 4)
            .execution_options(include_deleted=True)
        )
        assert old.is_deleted


@pytest.mark.parametrize(
    ("user_id", "change", "status"),
    [
        (3, {"assignments": [{"role": "admin", "farm_id": None}]}, 200),
        (4, {"assignments": []}, 422),
        (999, {"assignments": [{"role": "admin", "farm_id": None}]}, 404),
        (
            1,
            {"assignments": [{"role": "manager", "farm_id": 1}]},
            409,
        ),
        (1, {"assignments": [{"role": "admin", "farm_id": None}]}, 200),
    ],
)
def test_update_rules(client, admin, user_id, change, status):
    response = client.patch(f"/v1/users/{user_id}", json=change, headers=admin)

    assert response.status_code == status, response.text


def test_deactivate_and_restore(client, admin, authorization_db):
    operator = base.headers_for(client, "operator")

    assert client.delete("/v1/users/3", headers=admin).status_code == 204

    assert client.get("/v1/harvests", headers=operator).status_code == 401
    email = "operator@example.com"
    assert login(client, email, base.PASSWORD).status_code == 401
    assert client.get("/v1/users/3", headers=admin).status_code == 404
    assert client.delete("/v1/users/3", headers=admin).status_code == 404

    page = client.get(
        "/v1/users", params={"include_deleted": True}, headers=admin
    ).json()
    deleted = next(user for user in page["items"] if user["id"] == 3)
    assert deleted["is_deleted"]
    assert deleted["assignments"] == []

    body = {**NEW_USER, "email": email}
    conflict = client.post("/v1/users", json=body, headers=admin)
    assert conflict.status_code == 409
    assert "Restore" in conflict.json()["error"]["message"]

    restored = client.post("/v1/users/3/restore", json=RESTORE, headers=admin)
    assert restored.status_code == 200, restored.text
    assert restored.json()["assignments"] == [{"role": "manager", "farm_id": 2}]
    assert login(client, email, base.PASSWORD).status_code == 401
    assert login(client, email, "secret-pass-2").status_code == 200


@pytest.mark.parametrize(("user_id", "status"), [(2, 409), (999, 404)])
def test_restore_is_only_for_deactivated_users(client, admin, user_id, status):
    response = client.post(f"/v1/users/{user_id}/restore", json=RESTORE, headers=admin)

    assert response.status_code == status, response.text


def test_admin_cannot_deactivate_themselves(client, admin):
    assert client.delete("/v1/users/1", headers=admin).status_code == 409


@pytest.mark.parametrize("role", ["manager", "operator", None])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/v1/users", None),
        ("GET", "/v1/users/1", None),
        ("POST", "/v1/users", NEW_USER),
        (
            "PATCH",
            "/v1/users/3",
            {"assignments": [{"role": "admin", "farm_id": None}]},
        ),
        ("DELETE", "/v1/users/3", None),
        ("POST", "/v1/users/3/restore", RESTORE),
    ],
)
def test_only_admins_manage_users(client, authorization_db, role, method, path, body):
    headers = base.headers_for(client, role) if role else {}

    response = client.request(method, path, json=body, headers=headers)

    assert response.status_code == (403 if role else 401), response.text


def test_admin_rights_are_checked_again_after_the_lock():
    store = SimpleNamespace(
        lock_user_changes=lambda: None,
        list_permission_grants=lambda _: (),
        get_user=lambda _: object(),
    )

    with pytest.raises(ForbiddenError):
        UserService(store, actor_id=1).deactivate_user(2)
