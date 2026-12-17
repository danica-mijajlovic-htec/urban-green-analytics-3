import base64
import json
import logging
import re
import time

import jwt
import pytest

from api.data_access.health import get_health_repository
from api.main import app
from api.tests.conftest import (
    TEST_JWT_EXPIRE_MINUTES,
    TEST_JWT_SECRET,
    make_token,
)
from api.tests.fake_user_auth_store import EMAIL, PASSWORD

NOW = int(time.time())
OTHER_SECRET = "some-other-secret-" + "b" * 32
WRONG_LOGIN = "Incorrect email or password."


def login(client, username=EMAIL, password=PASSWORD):
    return client.post(
        "/v1/auth/login", data={"username": username, "password": password}
    )


# ----- building tokens, good and bad -----


def encode(claims, secret=TEST_JWT_SECRET, algorithm="HS256") -> str:
    return jwt.encode(claims, secret, algorithm=algorithm)


def payload(**changes):
    claims = {"sub": "1", "iat": NOW, "exp": NOW + 600}
    claims.update(changes)
    return claims


def without(claim: str) -> str:
    claims = payload()
    del claims[claim]
    return encode(claims)


def tampered_payload() -> str:
    header, _, signature = encode(payload()).split(".")
    raw = json.dumps(payload(sub="2")).encode()
    forged = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    return f"{header}.{forged}.{signature}"


def tampered_signature() -> str:
    header, body, signature = encode(payload()).split(".")
    first = "A" if signature[0] != "A" else "B"
    return f"{header}.{body}.{first}{signature[1:]}"


# Each value is what is sent in the Authorization header.
INVALID_HEADERS = {
    "empty header": "",
    "wrong scheme": "Basic dXNlcjpwYXNz",
    "scheme without a token": "Bearer",
    "not a jwt": "Bearer not-a-token",
    "junk segments": "Bearer a.b.c",
    "expired": f"Bearer {encode(payload(iat=NOW - 100, exp=NOW - 10))}",
    "signed with another key": f"Bearer {encode(payload(), OTHER_SECRET)}",
    "wrong algorithm": f"Bearer {encode(payload(), TEST_JWT_SECRET, 'HS384')}",
    "algorithm none": f"Bearer {jwt.encode(payload(), None, algorithm='none')}",
    "tampered payload": f"Bearer {tampered_payload()}",
    "tampered signature": f"Bearer {tampered_signature()}",
    "missing exp": f"Bearer {without('exp')}",
    "missing sub": f"Bearer {without('sub')}",
    "missing iat": f"Bearer {without('iat')}",
    "non-numeric subject": f"Bearer {encode(payload(sub='admin'))}",
}


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    error = response.json()["error"]
    assert error["code"] == "unauthorized"
    assert error["message"] == "Not authenticated."


# ----- tokens on protected endpoints -----


def test_a_valid_token_is_accepted(client, farm_store):
    assert client.get("/v1/farms").status_code == 200


def test_a_request_without_a_token_is_401(anonymous_client, farm_store):
    assert_unauthorized(anonymous_client.get("/v1/farms"))


@pytest.mark.parametrize("header", INVALID_HEADERS.values(), ids=INVALID_HEADERS.keys())
def test_an_invalid_token_is_401(anonymous_client, farm_store, header):
    response = anonymous_client.get("/v1/farms", headers={"Authorization": header})

    assert_unauthorized(response)


def test_a_token_that_just_expired_is_401(anonymous_client, farm_store):
    token = make_token(lifetime=60, now=NOW - 61)

    response = anonymous_client.get(
        "/v1/farms", headers={"Authorization": f"Bearer {token}"}
    )

    assert_unauthorized(response)


# ----- every endpoint except health and login -----

PUBLIC = {("GET", "/health"), ("POST", "/v1/auth/login")}
HTTP_METHODS = {"get", "put", "post", "patch", "delete"}


def registered_endpoints() -> list[tuple[str, str]]:
    """Every method and path in the API's own OpenAPI description."""
    paths = app.openapi()["paths"]
    return sorted(
        (method.upper(), path)
        for path, operations in paths.items()
        for method in operations
        if method in HTTP_METHODS
    )


PROTECTED = [e for e in registered_endpoints() if e not in PUBLIC]


def test_the_route_walk_finds_the_endpoints():
    endpoints = registered_endpoints()

    assert PUBLIC <= set(endpoints)
    assert ("GET", "/v1/farms") in PROTECTED
    assert ("DELETE", "/v1/harvests/{harvest_id}") in PROTECTED
    assert len(PROTECTED) > 20


@pytest.mark.parametrize(
    ("method", "path"),
    PROTECTED,
    ids=[f"{method} {path}" for method, path in PROTECTED],
)
def test_every_other_endpoint_requires_a_token(anonymous_client, method, path):
    url = re.sub(r"\{[^}]+\}", "1", path)

    assert_unauthorized(anonymous_client.request(method, url))


class ReachableDatabase:
    def is_database_reachable(self):
        return True


def test_health_needs_no_token(anonymous_client):
    app.dependency_overrides[get_health_repository] = ReachableDatabase

    assert anonymous_client.get("/health").status_code == 200


def test_login_needs_no_token(anonymous_client):
    # 422 (no form fields), not 401: the endpoint is reachable.
    assert anonymous_client.post("/v1/auth/login").status_code == 422


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_the_docs_stay_open(anonymous_client, path):
    assert anonymous_client.get(path).status_code == 200


def test_the_docs_offer_the_authorize_button(anonymous_client):
    schema = anonymous_client.get("/openapi.json").json()

    scheme = schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]
    assert scheme["flows"]["password"]["tokenUrl"] == "/v1/auth/login"
    assert "security" in schema["paths"]["/v1/farms"]["get"]
    assert "security" not in schema["paths"]["/v1/auth/login"]["post"]
    assert "security" not in schema["paths"]["/health"]["get"]


# ----- login -----


def test_login_returns_a_signed_token_with_an_expiry(anonymous_client, auth_store):
    response = login(anonymous_client)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == TEST_JWT_EXPIRE_MINUTES * 60
    claims = jwt.decode(body["access_token"], TEST_JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "1"
    assert claims["exp"] - claims["iat"] == body["expires_in"]


def test_the_token_from_login_opens_protected_endpoints(
    anonymous_client, auth_store, farm_store
):
    token = login(anonymous_client).json()["access_token"]

    response = anonymous_client.get(
        "/v1/farms", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200


def test_login_ignores_the_case_and_spaces_of_the_email(anonymous_client, auth_store):
    assert login(anonymous_client, f"  {EMAIL.upper()} ").status_code == 200


WRONG_LOGINS = {
    "wrong password": (EMAIL, "not-the-password"),
    "password in another case": (EMAIL, PASSWORD.upper()),
    "unknown email": ("nobody@example.com", PASSWORD),
    "password too long": (EMAIL, "x" * 5000),
    "email too long": ("a" * 300 + "@example.com", PASSWORD),
}


@pytest.mark.parametrize(
    ("username", "password"), WRONG_LOGINS.values(), ids=WRONG_LOGINS.keys()
)
def test_wrong_credentials_are_401(anonymous_client, auth_store, username, password):
    response = login(anonymous_client, username, password)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["message"] == WRONG_LOGIN
    assert "access_token" not in response.text


def test_a_deleted_user_cannot_log_in(anonymous_client, auth_store):
    auth_store.add_user("gone@example.com", is_deleted=True)

    assert login(anonymous_client, "gone@example.com").status_code == 401


def test_the_answer_does_not_say_what_was_wrong(anonymous_client, auth_store):
    wrong_password = login(anonymous_client, EMAIL, "not-the-password")
    unknown_email = login(anonymous_client, "nobody@example.com", PASSWORD)

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_an_unknown_email_still_costs_a_password_check(
    anonymous_client, auth_store, monkeypatch
):
    calls: list[str] = []
    monkeypatch.setattr("api.services.auth.verify_against_dummy_hash", calls.append)

    login(anonymous_client, "nobody@example.com", "whatever")
    login(anonymous_client)

    assert calls == ["whatever"]


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"username": EMAIL},
        {"password": PASSWORD},
        {"username": EMAIL, "password": ""},
    ],
)
def test_login_needs_both_fields(anonymous_client, auth_store, data):
    response = anonymous_client.post("/v1/auth/login", data=data)

    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_login_takes_a_form_not_json(anonymous_client, auth_store):
    response = anonymous_client.post(
        "/v1/auth/login", json={"username": EMAIL, "password": PASSWORD}
    )

    assert response.status_code == 422


def test_nothing_secret_is_logged(anonymous_client, auth_store, caplog):
    wrong = "another-wrong-password"
    with caplog.at_level(logging.DEBUG):
        token = login(anonymous_client).json()["access_token"]
        login(anonymous_client, EMAIL, wrong)
        anonymous_client.get("/v1/farms", headers={"Authorization": f"Bearer {token}x"})

    for secret in (PASSWORD, wrong, token, TEST_JWT_SECRET):
        assert secret not in caplog.text
