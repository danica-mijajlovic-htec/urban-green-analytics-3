import base64
import json
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from api.data_access.users import get_user_repository
from api.main import app
from api.routers.auth import LOGIN_PATH, get_current_user
from api.services.auth import credential_stamp
from api.tests.conftest import TEST_JWT_SECRET
from api.tests.fake_user_store import PASSWORD, PASSWORD_HASH, FakeUserStore


@pytest.fixture
def users(client: TestClient) -> FakeUserStore:
    fake = FakeUserStore()
    app.dependency_overrides[get_user_repository] = lambda: fake
    # These tests check the real token check, not a signed-in stand-in.
    app.dependency_overrides.pop(get_current_user, None)
    return fake


def login(client: TestClient, email: str, password: str):
    return client.post(LOGIN_PATH, data={"username": email, "password": password})


def token_for(sub: str = "1", secret: str = TEST_JWT_SECRET, **changes) -> str:
    now = int(time.time())
    claims = {
        "sub": sub,
        "iat": now,
        "exp": now + 900,
        "cred": credential_stamp(TEST_JWT_SECRET, sub, PASSWORD_HASH),
        **changes,
    }
    return jwt.encode(claims, secret, algorithm="HS256")


def tampered(token: str) -> str:
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["sub"] = "2"
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=")
    return f"{header}.{forged.decode()}.{signature}"


def test_login_returns_a_bearer_token(client, users):
    response = login(client, "Erika@Example.com", PASSWORD)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    claims = jwt.decode(body["access_token"], TEST_JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "1"
    assert claims["cred"] == credential_stamp(TEST_JWT_SECRET, "1", PASSWORD_HASH)
    assert PASSWORD_HASH not in claims.values()


@pytest.mark.parametrize(
    ("email", "password"),
    [("erika@example.com", "wrong"), ("nobody@example.com", PASSWORD)],
)
def test_bad_credentials_get_the_same_401(client, users, email, password):
    response = login(client, email, password)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"] == {
        "code": "unauthorized",
        "message": "Incorrect email or password.",
        "details": [],
    }


def test_login_without_a_password_is_422(client, users):
    response = client.post(LOGIN_PATH, data={"username": "erika@example.com"})

    assert response.status_code == 422


def test_a_token_from_login_opens_a_protected_endpoint(client, users, farm_store):
    token = login(client, "erika@example.com", PASSWORD).json()["access_token"]

    response = client.get("/v1/farms", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param(None, id="missing"),
        pytest.param("Bearer", id="empty"),
        pytest.param("Bearer abc", id="malformed"),
        pytest.param(f"Basic {token_for()}", id="wrong-scheme"),
        pytest.param(f"Bearer {tampered(token_for())}", id="tampered"),
        pytest.param(
            f"Bearer {token_for(secret='another-secret-that-is-long-enough!!')}",
            id="other-secret",
        ),
        pytest.param(
            "Bearer "
            + token_for(iat=int(time.time()) - 1000, exp=int(time.time()) - 100),
            id="expired",
        ),
    ],
)
def test_a_protected_endpoint_rejects_a_bad_token(client, users, authorization):
    headers = {"Authorization": authorization} if authorization else {}

    response = client.get("/v1/farms", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorized"


def test_every_v1_endpoint_except_login_needs_a_token(client):
    paths = app.openapi()["paths"]

    for path, operations in paths.items():
        for method, operation in operations.items():
            needs_token = "security" in operation
            if path == LOGIN_PATH or not path.startswith("/v1/"):
                assert not needs_token, f"{method.upper()} {path}"
            else:
                assert needs_token, f"{method.upper()} {path}"


def test_the_docs_authorize_button_logs_in_through_the_login_endpoint(client):
    schemes = app.openapi()["components"]["securitySchemes"]

    assert schemes["OAuth2PasswordBearer"]["flows"]["password"]["tokenUrl"] == (
        LOGIN_PATH
    )


def test_protected_endpoints_document_authorization_errors(client):
    paths = app.openapi()["paths"]

    for path, operations in paths.items():
        if path == LOGIN_PATH or not path.startswith("/v1/"):
            continue

        for method, operation in operations.items():
            responses = operation["responses"]

            assert "401" in responses, f"{method.upper()} {path}"
            assert "403" in responses, f"{method.upper()} {path}"


def test_create_harvest_documents_invalid_reference_error(client):
    operation = app.openapi()["paths"]["/v1/harvests"]["post"]

    assert "422" in operation["responses"]
    assert "404" not in operation["responses"]
