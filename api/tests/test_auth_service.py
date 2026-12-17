import time

import jwt
import pytest

from api.exceptions import UnauthorizedError
from api.security import create_access_token
from api.services.auth import AuthService, authenticate
from api.tests.fake_user_auth_store import EMAIL, PASSWORD, FakeUserAuthStore

SECRET = "service-test-secret-" + "c" * 32


def make_service(now: int = 1000) -> AuthService:
    store = FakeUserAuthStore()
    store.add_user()
    return AuthService(store, secret=SECRET, lifetime_seconds=900, clock=lambda: now)


def test_login_issues_a_token_that_starts_now_and_lasts_the_lifetime():
    response = make_service(now=1000).login(EMAIL, PASSWORD)

    claims = jwt.decode(
        response.access_token,
        SECRET,
        algorithms=["HS256"],
        options={"verify_exp": False},
    )
    assert response.expires_in == 900
    assert (claims["sub"], claims["iat"], claims["exp"]) == ("1", 1000, 1900)


def test_authenticate_returns_the_user_id_from_the_token():
    token = create_access_token(
        5, secret=SECRET, lifetime_seconds=60, now=int(time.time())
    )

    assert authenticate(token, secret=SECRET) == 5


@pytest.mark.parametrize("token", [None, "", "garbage"])
def test_authenticate_rejects_a_missing_or_bad_token(token):
    with pytest.raises(UnauthorizedError):
        authenticate(token, secret=SECRET)
