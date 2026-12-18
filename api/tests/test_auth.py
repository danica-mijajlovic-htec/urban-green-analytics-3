import asyncio
import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException, Request
from starlette.authentication import UnauthenticatedUser
from starlette.requests import HTTPConnection

from api.authentication import (
    JWTAuthenticationBackend,
    JWTUser,
    get_current_user,
)
from api.config import get_settings
from api.data_access.health import get_health_repository
from api.main import app
from api.security import (
    DUMMY_HASH,
    create_access_token,
    decode_access_token,
    hash_password,
)
from api.services import auth

TEST_PASSWORD = "test-login-password"


def remove_auth_header(client):
    client.headers.pop("Authorization", None)


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorized"


def test_login_with_valid_credentials(client, auth_repository, farm_store):
    remove_auth_header(client)

    auth_repository.user.password_hash = hash_password(TEST_PASSWORD)

    response = client.post(
        "/v1/login",
        data={
            "username": auth_repository.user.email,
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"

    body = response.json()

    assert body["token_type"] == "bearer"

    token = body["access_token"]

    assert decode_access_token(token, get_settings()) == (auth_repository.user.id)

    protected_response = client.get(
        "/v1/farms",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert protected_response.status_code == 200


def test_invalid_credentials_return_identical_errors(client):
    remove_auth_header(client)

    wrong_password = client.post(
        "/v1/login",
        data={
            "username": "test@example.com",
            "password": "wrong-password",
        },
    )

    unknown_user = client.post(
        "/v1/login",
        data={
            "username": "unknown@example.com",
            "password": "wrong-password",
        },
    )

    assert_unauthorized(wrong_password)
    assert_unauthorized(unknown_user)

    assert wrong_password.json() == unknown_user.json()
    assert wrong_password.json()["error"]["message"] == ("Invalid email or password.")


def test_unknown_user_still_checks_dummy_hash(monkeypatch, auth_repository):
    calls = []

    def fake_verify(password, password_hash):
        calls.append(password_hash)
        return True

    monkeypatch.setattr(auth, "verify_password", fake_verify)

    result = auth.authenticate_user(
        auth_repository,
        "unknown@example.com",
        TEST_PASSWORD,
    )

    assert result is None
    assert calls == [DUMMY_HASH]


def test_deleted_user_cannot_log_in(client, auth_repository):
    remove_auth_header(client)

    auth_repository.user.password_hash = hash_password(TEST_PASSWORD)
    auth_repository.user.is_deleted = True

    response = client.post(
        "/v1/login",
        data={
            "username": auth_repository.user.email,
            "password": TEST_PASSWORD,
        },
    )

    assert_unauthorized(response)


def test_token_of_deleted_user_is_rejected(client, auth_repository):
    auth_repository.user.is_deleted = True

    response = client.get("/v1/farms")

    assert_unauthorized(response)


def test_token_of_nonexistent_user_is_rejected(client):
    token = create_access_token(999, get_settings())

    response = client.get(
        "/v1/farms",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert_unauthorized(response)


def invalid_authorization(kind):
    settings = get_settings()

    if kind == "missing":
        return None

    if kind == "wrong-scheme":
        return "Basic invalid"

    if kind == "empty-bearer":
        return "Bearer"

    if kind == "malformed":
        return "Bearer invalid-token"

    if kind == "tampered":
        token = create_access_token(1, settings)
        header, payload, signature = token.split(".")

        replacement = "A" if signature[0] != "A" else "B"

        token = f"{header}.{payload}.{replacement}{signature[1:]}"

        return f"Bearer {token}"

    now = datetime.now(UTC)

    payload = {
        "sub": "1",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }

    secret = settings.jwt_secret_key.get_secret_value()
    algorithm = "HS256"

    if kind == "expired":
        payload["iat"] = now - timedelta(minutes=10)
        payload["exp"] = now - timedelta(minutes=1)

    elif kind == "wrong-key":
        secret = "another-test-only-signing-key-123456789"

    elif kind == "wrong-algorithm":
        algorithm = "HS384"
        secret = "x" * 64

    elif kind == "unsigned":
        algorithm = "none"
        secret = ""

    elif kind == "missing-expiry":
        del payload["exp"]

    token = jwt.encode(payload, secret, algorithm=algorithm)

    return f"Bearer {token}"


@pytest.mark.parametrize(
    "kind",
    [
        "missing",
        "wrong-scheme",
        "empty-bearer",
        "malformed",
        "tampered",
        "expired",
        "wrong-key",
        "wrong-algorithm",
        "unsigned",
        "missing-expiry",
    ],
)
def test_every_protected_endpoint_rejects_invalid_tokens(client, kind):
    remove_auth_header(client)

    schema = client.get("/openapi.json").json()

    authorization = invalid_authorization(kind)

    headers = {"Content-Type": "application/json"}

    if authorization is not None:
        headers["Authorization"] = authorization

    tested = 0

    for path, operations in schema["paths"].items():
        if not path.startswith("/v1/") or path == "/v1/login":
            continue

        url = re.sub(r"\{[^}]+\}", "1", path)

        for method in operations:
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue

            response = client.request(
                method.upper(),
                url,
                headers=headers,
                content=b"{",
            )

            assert response.status_code == 401, f"{method} {url}"
            assert_unauthorized(response)

            tested += 1

    assert tested > 0


def test_duplicate_authorization_headers_are_rejected(client):
    remove_auth_header(client)

    token = create_access_token(1, get_settings())

    response = client.get(
        "/v1/farms",
        headers=[
            ("Authorization", f"Bearer {token}"),
            ("Authorization", f"Bearer {token}"),
        ],
    )

    assert_unauthorized(response)


def test_health_remains_public(client):
    class HealthyDatabase:
        def is_database_reachable(self):
            return True

    app.dependency_overrides[get_health_repository] = HealthyDatabase

    remove_auth_header(client)

    assert client.get("/health").status_code == 200

    response = client.get(
        "/health",
        headers={"Authorization": "Bearer invalid"},
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "path",
    ["/docs", "/redoc", "/openapi.json"],
)
def test_documentation_remains_public(client, path):
    remove_auth_header(client)

    assert client.get(path).status_code == 200


def test_openapi_declares_oauth2_security(client):
    remove_auth_header(client)

    schema = client.get("/openapi.json").json()

    scheme = schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]

    assert scheme["type"] == "oauth2"
    assert scheme["flows"]["password"]["tokenUrl"] == "v1/login"

    assert not schema["paths"]["/v1/login"]["post"].get("security")
    assert not schema["paths"]["/health"]["get"].get("security")

    for path, operations in schema["paths"].items():
        if not path.startswith("/v1/") or path == "/v1/login":
            continue

        for method, operation in operations.items():
            if method in {"get", "post", "put", "patch", "delete"}:
                assert operation["security"] == [{"OAuth2PasswordBearer": []}]


def test_jwt_user_represents_authenticated_identity():
    user = JWTUser(42)

    assert user.is_authenticated is True
    assert user.user_id == 42
    assert user.display_name == "42"
    assert user.identity == "42"


def test_public_path_with_root_path():
    connection = HTTPConnection(
        {
            "type": "http",
            "path": "/gateway/v1/login",
            "root_path": "/gateway",
            "headers": [],
        }
    )

    backend = JWTAuthenticationBackend()

    assert asyncio.run(backend.authenticate(connection)) is None


def test_dependency_rejects_unauthenticated_user(auth_repository):
    request = Request(
        {
            "type": "http",
            "user": UnauthenticatedUser(),
        }
    )

    with pytest.raises(HTTPException) as exc:
        get_current_user(request, None, auth_repository)

    assert exc.value.status_code == 401


def test_login_normalizes_email(client, auth_repository):
    remove_auth_header(client)

    auth_repository.user.password_hash = hash_password(TEST_PASSWORD)

    response = client.post(
        "/v1/login",
        data={
            "username": f" {auth_repository.user.email.upper()} ",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200
