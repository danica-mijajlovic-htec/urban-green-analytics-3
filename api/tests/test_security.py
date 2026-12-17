import time

import jwt
import pytest

from api.services.security import (
    create_access_token,
    hash_password,
    read_user_id,
    verify_password,
)

SECRET = "s" * 64
NOW = int(time.time())  # PyJWT checks expiry against the real clock


def valid_token(user_id: int = 1) -> str:
    return create_access_token(user_id, secret=SECRET, expires_in=3600, now=NOW)


@pytest.fixture(scope="module")
def stored_hash() -> str:
    return hash_password("urbangreen")


def test_the_same_password_gets_a_different_hash_each_time(stored_hash):
    assert hash_password("urbangreen") != stored_hash


def test_verify_accepts_the_right_password_only(stored_hash):
    assert verify_password("urbangreen", stored_hash) is True
    assert verify_password("wrong", stored_hash) is False


def test_a_valid_token_gives_back_the_user_id():
    assert read_user_id(valid_token(42), SECRET) == 42


def test_the_token_carries_an_expiry():
    claims = jwt.decode(valid_token(), SECRET, algorithms=["HS256"])

    assert claims["exp"] - claims["iat"] == 3600
    assert claims["sub"] == "1"


def test_an_expired_token_is_rejected():
    token = create_access_token(1, secret=SECRET, expires_in=60, now=NOW - 3600)

    assert read_user_id(token, SECRET) is None


def test_a_token_signed_with_another_secret_is_rejected():
    token = create_access_token(1, secret="o" * 32, expires_in=3600, now=NOW)

    assert read_user_id(token, SECRET) is None


def test_a_token_with_a_changed_payload_is_rejected():
    header, _, signature = valid_token(1).split(".")
    other_payload = valid_token(2).split(".")[1]

    assert read_user_id(f"{header}.{other_payload}.{signature}", SECRET) is None


def test_a_token_with_a_changed_signature_is_rejected():
    header, payload, _ = valid_token().split(".")

    assert read_user_id(f"{header}.{payload}.{'A' * 43}", SECRET) is None


def test_an_unsigned_token_is_rejected():
    token = jwt.encode({"sub": "1", "exp": NOW + 3600}, None, algorithm="none")

    assert read_user_id(token, SECRET) is None


def test_a_token_signed_with_another_algorithm_is_rejected():
    token = jwt.encode({"sub": "1", "exp": NOW + 3600}, SECRET, algorithm="HS512")

    assert read_user_id(token, SECRET) is None


@pytest.mark.parametrize(
    "claims", [{"sub": "1"}, {"exp": NOW + 3600}, {"sub": "abc", "exp": NOW + 3600}]
)
def test_a_token_missing_a_claim_or_with_a_bad_subject_is_rejected(claims):
    assert read_user_id(jwt.encode(claims, SECRET, algorithm="HS256"), SECRET) is None


@pytest.mark.parametrize("token", ["", "not-a-token", "a.b.c"])
def test_text_that_is_not_a_token_is_rejected(token):
    assert read_user_id(token, SECRET) is None
