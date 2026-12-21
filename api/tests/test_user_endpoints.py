from types import SimpleNamespace

import pytest

from api.authorization_types import PermissionGrant
from api.data_access.users import get_user_repository
from api.main import app
from api.routers.auth import LOGIN_PATH, get_current_user
from api.tests.fake_user_store import PASSWORD

NEW_USER = {
    "email": "new@example.com",
    "full_name": "New User",
    "password": "a-long-enough-password",
    "assignments": [{"role": "operator", "farm_ids": [1]}],
}
PUBLIC_FIELDS = {
    "id",
    "email",
    "full_name",
    "assignments",
    "created_at",
    "updated_at",
}


@pytest.fixture
def user_store(client):
    return app.dependency_overrides[get_user_repository]()


def test_create_returns_201_with_location_and_only_public_fields(client):
    response = client.post("/v1/users", json=NEW_USER)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/users/3")
    assert set(response.json()) == PUBLIC_FIELDS


def test_a_rejected_password_is_not_echoed_back(client):
    response = client.post("/v1/users", json={**NEW_USER, "password": "tooshort"})

    assert response.status_code == 422
    assert "tooshort" not in response.text


def test_list_returns_a_page_of_users(client):
    response = client.get("/v1/users", params={"limit": 1})

    body = response.json()
    assert response.status_code == 200
    assert (body["total"], body["limit"], body["offset"]) == (2, 1, 0)
    assert [set(item) for item in body["items"]] == [PUBLIC_FIELDS]


def test_get_returns_the_user(client):
    response = client.get("/v1/users/1")

    assert response.status_code == 200
    assert response.json()["assignments"] == [{"role": "admin", "farm_ids": []}]


def test_changing_assignments_returns_the_updated_user(client):
    response = client.put(
        "/v1/users/2/assignments",
        json={"assignments": [{"role": "manager", "farm_ids": [1, 2]}]},
    )

    assert response.status_code == 200
    assert response.json()["assignments"] == [{"role": "manager", "farm_ids": [1, 2]}]


def test_deactivating_returns_204_and_the_user_is_gone(client):
    response = client.delete("/v1/users/2")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/v1/users/2").json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "grant", [PermissionGrant("manager", 1), PermissionGrant("operator", 1)]
)
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/v1/users", None),
        ("post", "/v1/users", NEW_USER),
        ("get", "/v1/users/1", None),
        (
            "put",
            "/v1/users/1/assignments",
            {"assignments": [{"role": "operator", "farm_ids": [1]}]},
        ),
        ("delete", "/v1/users/1", None),
    ],
)
def test_managers_and_operators_are_refused_and_nothing_changes(
    client, user_store, grant, method, path, body
):
    user_store.grants[2] = (grant,)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=2, email="max@example.com"
    )

    response = client.request(method, path, json=body)

    assert response.status_code == 403
    assert len(user_store.users) == 2
    assert not user_store.users[1].is_deleted
    assert user_store.grants[1] == (PermissionGrant("admin", None),)


def sign_in(client, email="erika@example.com", password=PASSWORD):
    response = client.post(LOGIN_PATH, data={"username": email, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def real_tokens(client):
    # Tests below use real token checks, not a signed-in stand-in.
    app.dependency_overrides.pop(get_current_user, None)


def test_a_new_user_can_log_in_with_any_casing_of_their_email(client, real_tokens):
    admin = sign_in(client)

    created = client.post(
        "/v1/users", json={**NEW_USER, "email": " New@Example.com "}, headers=admin
    )
    response = client.post(
        LOGIN_PATH,
        data={"username": "NEW@EXAMPLE.COM", "password": NEW_USER["password"]},
    )

    assert created.json()["email"] == "new@example.com"
    assert response.status_code == 200


def test_a_deactivated_user_cannot_log_in_and_their_old_token_stops_working(
    client, real_tokens
):
    max_token = sign_in(client, "max@example.com")
    assert client.get("/v1/users/1", headers=max_token).status_code == 403

    client.delete("/v1/users/2", headers=sign_in(client))

    assert client.get("/v1/users/1", headers=max_token).status_code == 401
    login = client.post(
        LOGIN_PATH, data={"username": "max@example.com", "password": PASSWORD}
    )
    assert login.status_code == 401


def test_role_changes_apply_to_the_next_request_with_the_same_token(
    client, real_tokens
):
    admin = sign_in(client)
    max_token = sign_in(client, "max@example.com")
    assert client.get("/v1/users", headers=max_token).status_code == 403

    client.put(
        "/v1/users/2/assignments",
        json={"assignments": [{"role": "admin"}]},
        headers=admin,
    )
    assert client.get("/v1/users", headers=max_token).status_code == 200

    client.put(
        "/v1/users/2/assignments",
        json={"assignments": [{"role": "operator", "farm_ids": [1]}]},
        headers=admin,
    )
    assert client.get("/v1/users", headers=max_token).status_code == 403


def test_an_admin_can_deactivate_themselves_only_while_another_admin_exists(
    client, real_tokens
):
    admin = sign_in(client)

    refused = client.delete("/v1/users/1", headers=admin)

    assert refused.status_code == 409
    assert client.get("/v1/users/1", headers=admin).status_code == 200

    client.put(
        "/v1/users/2/assignments",
        json={"assignments": [{"role": "admin"}]},
        headers=admin,
    )
    assert client.delete("/v1/users/1", headers=admin).status_code == 204
    assert client.get("/v1/users/1", headers=admin).status_code == 401
