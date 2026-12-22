from types import SimpleNamespace

import pytest

from api.data_access.users import get_user_repository
from api.main import app
from api.routers.auth import get_current_user
from api.tests.fake_user_admin_store import FakeUserAdminStore

ADMIN_ID, ANA_ID, OTTO_ID, OLD_ID = 1, 2, 3, 4

NEW_USER = {
    "email": "New.User@Example.com",
    "full_name": "New User",
    "password": "a-long-password",
    "grants": [{"role": "operator", "farm_id": 3}],
}


@pytest.fixture
def users(client):
    store = FakeUserAdminStore(farm_ids={1, 2, 3})
    store.add("admin@example.com", [("admin", None)])
    store.add("ana@example.com", [("manager", 1), ("manager", 2)])
    store.add("otto@example.com", [("operator", 3)])
    store.add("old@example.com", [], is_deleted=True)
    app.dependency_overrides[get_user_repository] = lambda: store
    return store


def sign_in_as(user_id):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)


def error_fields(response):
    return {detail["field"] for detail in response.json()["error"]["details"]}


def one_grant(role, farm_id=None):
    return {"grants": [{"role": role, "farm_id": farm_id}]}


def comeback(role, farm_id=None):
    return {**one_grant(role, farm_id), "password": "a-new-long-password"}


# Listing and viewing.


def test_lists_active_users_without_passwords(client, users):
    response = client.get("/v1/users")

    assert response.status_code == 200
    body = response.json()
    assert [user["id"] for user in body["items"]] == [ADMIN_ID, ANA_ID, OTTO_ID]
    assert body["total"] == 3
    assert body["items"][1]["grants"] == [
        {"role": "manager", "farm_id": 1},
        {"role": "manager", "farm_id": 2},
    ]
    assert "password" not in response.text


def test_lists_deactivated_users(client, users):
    response = client.get("/v1/users", params={"deactivated": True})

    assert [user["id"] for user in response.json()["items"]] == [OLD_ID]


def test_gets_a_deactivated_user(client, users):
    response = client.get(f"/v1/users/{OLD_ID}")

    assert response.status_code == 200
    assert response.json()["is_deleted"] is True
    assert "password" not in response.text


def test_a_missing_user_is_not_found(client, users):
    assert client.get("/v1/users/99").status_code == 404


# Creating.


def test_creates_a_user(client, users):
    response = client.post("/v1/users", json=NEW_USER)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/users/5")
    body = response.json()
    assert body["email"] == "new.user@example.com"
    assert body["grants"] == [{"role": "operator", "farm_id": 3}]
    assert body["is_deleted"] is False
    assert "password" not in response.text


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"email": "not-an-email"}, "body.email"),
        ({"password": "short"}, "body.password"),
        ({"password": " a-long-password"}, "body.password"),
        ({"password": "x" * 14}, "body.password"),
        ({"password_hash": "x"}, "body.password_hash"),
        ({"grants": []}, "body.grants"),
        ({"grants": [{"role": "boss", "farm_id": 1}]}, "body.grants"),
        (
            {
                "grants": [
                    {"role": "operator", "farm_id": 1},
                    {"role": "operator", "farm_id": 2},
                ]
            },
            "body.grants",
        ),
        (one_grant("manager", 9), "body.grants"),
    ],
)
def test_refuses_an_invalid_user(client, users, overrides, field):
    response = client.post("/v1/users", json={**NEW_USER, **overrides})

    assert response.status_code == 422
    assert any(name.startswith(field) for name in error_fields(response))


def test_refuses_an_email_in_use(client, users):
    response = client.post("/v1/users", json={**NEW_USER, "email": "ANA@example.com"})

    assert response.status_code == 409


# Changing roles and farms.


def test_changes_roles_and_farms(client, users):
    response = client.put(f"/v1/users/{ANA_ID}/grants", json=one_grant("operator", 1))

    assert response.status_code == 200
    assert response.json()["grants"] == [{"role": "operator", "farm_id": 1}]


def test_a_new_role_counts_from_the_next_request(client, users):
    sign_in_as(ANA_ID)
    assert client.get("/v1/users").status_code == 403

    sign_in_as(ADMIN_ID)
    client.put(f"/v1/users/{ANA_ID}/grants", json=one_grant("admin"))

    sign_in_as(ANA_ID)
    assert client.get("/v1/users").status_code == 200


def test_an_admin_cannot_change_their_own_roles(client, users):
    response = client.put(f"/v1/users/{ADMIN_ID}/grants", json=one_grant("manager", 1))

    assert response.status_code == 409


# Deactivating and reactivating.


def test_deactivates_a_user_and_their_roles(client, users):
    response = client.delete(f"/v1/users/{OTTO_ID}")

    assert response.status_code == 204
    user = client.get(f"/v1/users/{OTTO_ID}").json()
    assert user["is_deleted"] is True
    assert user["grants"] == []


def test_an_admin_cannot_deactivate_themselves(client, users):
    assert client.delete(f"/v1/users/{ADMIN_ID}").status_code == 409


def test_reactivates_a_user(client, users):
    response = client.post(
        f"/v1/users/{OLD_ID}/reactivate", json=comeback("operator", 2)
    )

    assert response.status_code == 200
    assert response.json()["is_deleted"] is False
    assert response.json()["grants"] == [{"role": "operator", "farm_id": 2}]


def test_an_active_user_cannot_be_reactivated(client, users):
    response = client.post(
        f"/v1/users/{ANA_ID}/reactivate", json=comeback("operator", 2)
    )

    assert response.status_code == 409


# Only admins.

ENDPOINTS = [
    ("get", "/v1/users", None),
    ("post", "/v1/users", NEW_USER),
    ("get", f"/v1/users/{OTTO_ID}", None),
    ("put", f"/v1/users/{OTTO_ID}/grants", one_grant("manager", 1)),
    ("delete", f"/v1/users/{OTTO_ID}", None),
    ("post", f"/v1/users/{OLD_ID}/reactivate", comeback("manager", 1)),
]


@pytest.mark.parametrize("user_id", [ANA_ID, OTTO_ID], ids=["manager", "operator"])
@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_managers_and_operators_are_refused(client, users, user_id, method, path, body):
    sign_in_as(user_id)

    response = client.request(method, path, json=body)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_reactivating_needs_a_new_password(client, users):
    response = client.post(
        f"/v1/users/{OLD_ID}/reactivate", json=one_grant("operator", 2)
    )

    assert response.status_code == 422
    assert "body.password" in error_fields(response)
