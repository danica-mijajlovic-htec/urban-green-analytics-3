import base64
import json
from types import SimpleNamespace

import jwt
import pytest
from pydantic import SecretStr

from api.config import get_settings
from api.data_access.farms import get_farm_repository
from api.data_access.users import get_user_repository
from api.main import app
from api.services.auth import create_access_token
from api.services.clock import now_epoch
from api.services.passwords import hash_password
from api.tests.conftest import TEST_SECRET
from api.tests.fake_farm_store import FakeFarmSensorStore

PASSWORD = "urbangreen"
USER = SimpleNamespace(
    id=7, email="erika@example.com", password_hash=hash_password(PASSWORD)
)
PROTECTED = "/v1/farms"


class FakeUserStore:
    def get_user_by_email(self, email):
        return USER if email == USER.email else None


@pytest.fixture
def api(anonymous_client):
    app.dependency_overrides[get_user_repository] = FakeUserStore
    app.dependency_overrides[get_farm_repository] = FakeFarmSensorStore
    return anonymous_client


def log_in(api, username=USER.email, password=PASSWORD):
    return api.post("/v1/auth/login", data={"username": username, "password": password})


def b64(part: dict) -> str:
    raw = json.dumps(part).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def valid_token(user_id=USER.id):
    return create_access_token(user_id, SecretStr(TEST_SECRET), now_epoch(), 600)


# --- Login ---


def test_login_returns_a_signed_token_with_an_expiry(api):
    response = log_in(api)

    assert response.status_code == 200
    body = response.json()
    lifetime = get_settings().jwt_expire_minutes * 60
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == lifetime
    claims = jwt.decode(body["access_token"], TEST_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "7"
    assert claims["exp"] - claims["iat"] == lifetime


def test_login_ignores_case_and_spaces_in_the_email(api):
    assert log_in(api, username="  Erika@Example.COM ").status_code == 200


def test_wrong_password_and_unknown_email_get_the_same_401(api):
    wrong_password = log_in(api, password="not-the-password")
    unknown_email = log_in(api, username="nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "unauthorized"
    assert wrong_password.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("data", [{}, {"username": USER.email}, {"password": "x"}])
def test_login_needs_both_form_fields(api, data):
    assert api.post("/v1/auth/login", data=data).status_code == 422


def test_login_takes_a_form_not_json(api):
    body = {"username": USER.email, "password": PASSWORD}

    assert api.post("/v1/auth/login", json=body).status_code == 422


# --- Tokens ---


def test_a_token_from_login_opens_protected_endpoints(api):
    token = log_in(api).json()["access_token"]

    response = api.get(PROTECTED, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200


def tampered_token():
    # Keeps the real signature but claims to be user 1.
    header, _, signature = valid_token().split(".")
    now = now_epoch()
    payload = b64({"sub": "1", "iat": now, "exp": now + 600})
    return f"{header}.{payload}.{signature}"


def unsigned_token():
    # "alg": "none" means no signature at all.
    now = now_epoch()
    claims = {"sub": "7", "iat": now, "exp": now + 600}
    return f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}."


def expired_token():
    an_hour_ago = now_epoch() - 3600
    return create_access_token(7, SecretStr(TEST_SECRET), an_hour_ago, 60)


def token_without_expiry():
    return jwt.encode({"sub": "7", "iat": now_epoch()}, TEST_SECRET, "HS256")


def token_with_another_secret():
    other = SecretStr("another-secret-that-is-also-long-enough")
    return create_access_token(7, other, now_epoch(), 600)


def token_with_a_non_numeric_user():
    now = now_epoch()
    claims = {"sub": "abc", "iat": now, "exp": now + 600}
    return jwt.encode(claims, TEST_SECRET, "HS256")


@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param(lambda: None, id="missing"),
        pytest.param(lambda: f"Basic {valid_token()}", id="not-bearer"),
        pytest.param(lambda: "Bearer not-a-jwt", id="malformed"),
        pytest.param(lambda: f"Bearer {tampered_token()}", id="tampered"),
        pytest.param(lambda: f"Bearer {unsigned_token()}", id="unsigned"),
        pytest.param(
            lambda: f"Bearer {token_with_another_secret()}", id="other-secret"
        ),
        pytest.param(lambda: f"Bearer {expired_token()}", id="expired"),
        pytest.param(lambda: f"Bearer {token_without_expiry()}", id="no-expiry"),
        pytest.param(
            lambda: f"Bearer {token_with_a_non_numeric_user()}", id="bad-user"
        ),
    ],
)
def test_protected_endpoints_reject_bad_tokens(api, authorization):
    value = authorization()
    headers = {} if value is None else {"Authorization": value}

    response = api.get(PROTECTED, headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"
