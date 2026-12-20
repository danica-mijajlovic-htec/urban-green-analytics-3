import base64
import json
import time

import jwt
import pytest

from api.exceptions import UnauthorizedError
from api.services.auth import BAD_CREDENTIALS, BAD_TOKEN, AuthService
from api.services.passwords import password_hash
from api.tests.fake_user_store import PASSWORD, FakeUserStore

SECRET = "a-secret-that-is-long-enough-for-hs256"


class CountingHasher:
    """Counts password checks, shows both failures do the same work."""

    def __init__(self):
        self.checks = 0

    def verify(self, password, hash):
        self.checks += 1
        return password_hash.verify(password, hash)


@pytest.fixture
def store() -> FakeUserStore:
    return FakeUserStore()


@pytest.fixture
def service(store) -> AuthService:
    return AuthService(store, secret=SECRET, token_minutes=15)


def claims_of(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"])


def token_for(sub: str = "1", **changes) -> str:
    now = int(time.time())
    claims = {"sub": sub, "iat": now, "exp": now + 900, **changes}
    return jwt.encode(claims, SECRET, algorithm="HS256")


def test_login_returns_a_token_that_expires_in_15_minutes(service):
    token = service.login("erika@example.com", PASSWORD)

    claims = claims_of(token.access_token)
    assert token.token_type == "bearer"
    assert token.expires_in == 900
    assert claims["sub"] == "1"
    assert claims["exp"] - claims["iat"] == 900


def test_login_ignores_case_and_spaces_in_the_email(service):
    token = service.login("  Erika@Example.COM ", PASSWORD)

    assert claims_of(token.access_token)["sub"] == "1"


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("erika@example.com", "wrong-password"),
        ("nobody@example.com", PASSWORD),
    ],
)
def test_wrong_email_or_password_get_the_same_401(store, email, password):
    hasher = CountingHasher()
    service = AuthService(store, secret=SECRET, token_minutes=15, hasher=hasher)

    with pytest.raises(UnauthorizedError) as error:
        service.login(email, password)

    assert error.value.message == BAD_CREDENTIALS
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}
    assert hasher.checks == 1


def test_a_deleted_user_cannot_log_in(service, store):
    store.users[1].is_deleted = True

    with pytest.raises(UnauthorizedError):
        service.login("erika@example.com", PASSWORD)


def test_a_valid_token_gives_its_role_and_farms(service):
    token = service.login("max@example.com", PASSWORD).access_token

    principal = service.current_user(token)

    assert principal.user_id == 2
    assert principal.grants == {("operator", 2)}


def tampered(token: str) -> str:
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["sub"] = "2"
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=")
    return f"{header}.{forged.decode()}.{signature}"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(None, id="missing"),
        pytest.param("", id="empty"),
        pytest.param("abc", id="malformed"),
        pytest.param("a.b.c", id="malformed-parts"),
        pytest.param(tampered(token_for()), id="tampered"),
        pytest.param(
            jwt.encode(
                {"sub": "1", "iat": 1, "exp": 2**40},
                "another-secret-that-is-long-enough!!",
                algorithm="HS256",
            ),
            id="other-secret",
        ),
        pytest.param(
            token_for(iat=int(time.time()) - 1000, exp=int(time.time()) - 100),
            id="expired",
        ),
        pytest.param(
            jwt.encode({"sub": "1", "iat": 1, "exp": 2**40}, "", algorithm="none"),
            id="alg-none",
        ),
        pytest.param(
            jwt.encode({"sub": "1", "iat": 1}, SECRET, algorithm="HS256"),
            id="no-expiry",
        ),
        pytest.param(token_for(sub="abc"), id="sub-not-a-number"),
        pytest.param(token_for(sub="99"), id="unknown-user"),
    ],
)
def test_every_kind_of_bad_token_is_401(service, token):
    with pytest.raises(UnauthorizedError) as error:
        service.current_user(token)

    assert error.value.message == BAD_TOKEN
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}


def test_the_token_of_a_deleted_user_stops_working(service, store):
    token = service.login("erika@example.com", PASSWORD).access_token
    store.users[1].is_deleted = True

    with pytest.raises(UnauthorizedError):
        service.current_user(token)


def test_an_old_token_gets_the_permissions_the_user_has_now(service):
    token = service.login("max@example.com", PASSWORD).access_token
    service.store.permissions[2] = []

    assert service.current_user(token).grants == frozenset()
