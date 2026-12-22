import base64
import json
import time

import jwt
import pytest

from api.exceptions import UnauthorizedError
from api.services.auth import BAD_CREDENTIALS, BAD_TOKEN, AuthService, credential_stamp
from api.services.passwords import password_hash
from api.tests.fake_user_store import PASSWORD, PASSWORD_HASH, FakeUserStore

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
    claims = {
        "sub": sub,
        "iat": now,
        "exp": now + 900,
        "cred": credential_stamp(SECRET, sub, PASSWORD_HASH),
        **changes,
    }
    return jwt.encode(claims, SECRET, algorithm="HS256")


def test_login_returns_a_token_that_expires_in_15_minutes(service):
    token = service.login("erika@example.com", PASSWORD)

    claims = claims_of(token.access_token)
    assert token.token_type == "bearer"
    assert token.expires_in == 900
    assert claims["sub"] == "1"
    assert claims["cred"] == credential_stamp(SECRET, "1", PASSWORD_HASH)
    assert PASSWORD_HASH not in claims.values()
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


def test_a_valid_token_gives_its_user(service):
    token = service.login("erika@example.com", PASSWORD).access_token

    assert service.current_user(token).email == "erika@example.com"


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
            jwt.encode(
                {"sub": "1", "iat": 1, "cred": "0" * 64}, SECRET, algorithm="HS256"
            ),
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


def test_token_without_credential_stamp_is_rejected(service):
    now = int(time.time())
    token = jwt.encode(
        {"sub": "1", "iat": now, "exp": now + 900},
        SECRET,
        algorithm="HS256",
    )

    with pytest.raises(UnauthorizedError):
        service.current_user(token)


@pytest.mark.parametrize(
    "stamp",
    [-1, 0, 0.0, True, None, "invalid", "é"],
)
def test_invalid_credential_stamp_is_rejected(service, stamp):
    token = token_for(cred=stamp)

    with pytest.raises(UnauthorizedError):
        service.current_user(token)


def test_token_is_rejected_after_password_change(service, store):
    token = service.login("erika@example.com", PASSWORD).access_token

    store.users[1].password_hash = password_hash.hash("a new secure passphrase")

    with pytest.raises(UnauthorizedError):
        service.current_user(token)


def test_old_token_stays_invalid_after_reactivation(service, store):
    old_token = service.login("erika@example.com", PASSWORD).access_token
    original_hash = store.users[1].password_hash

    store.users[1].is_deleted = True

    with pytest.raises(UnauthorizedError):
        service.current_user(old_token)

    store.users[1].is_deleted = False
    store.users[1].password_hash = password_hash.hash(PASSWORD)

    assert store.users[1].password_hash != original_hash

    with pytest.raises(UnauthorizedError):
        service.current_user(old_token)

    new_token = service.login("erika@example.com", PASSWORD).access_token

    assert claims_of(new_token)["cred"] != claims_of(old_token)["cred"]
    assert service.current_user(new_token).id == 1
