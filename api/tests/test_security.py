import base64
import json
import time

import jwt
import pytest

from api.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_against_dummy_hash,
    verify_password,
)

SECRET = "unit-test-secret-" + "a" * 32
OTHER_SECRET = "some-other-secret-" + "b" * 32
NOW = int(time.time())


def encode(payload, secret=SECRET, algorithm="HS256") -> str:
    return jwt.encode(payload, secret, algorithm=algorithm)


def valid_payload(**changes):
    payload = {"sub": "7", "iat": NOW, "exp": NOW + 600}
    payload.update(changes)
    return payload


def without(claim: str) -> str:
    payload = valid_payload()
    del payload[claim]
    return encode(payload)


def b64(data: dict) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def tampered_payload() -> str:
    header, _, signature = encode(valid_payload()).split(".")
    return f"{header}.{b64(valid_payload(sub='1'))}.{signature}"


def tampered_signature() -> str:
    header, payload, signature = encode(valid_payload()).split(".")
    first = "A" if signature[0] != "A" else "B"
    return f"{header}.{payload}.{first}{signature[1:]}"


INVALID_TOKENS = {
    "empty": "",
    "random text": "not-a-token",
    "junk segments": "a.b.c",
    "two segments": "a.b",
    "expired": encode(valid_payload(iat=NOW - 100, exp=NOW - 10)),
    "signed with another key": encode(valid_payload(), OTHER_SECRET),
    "wrong algorithm": encode(valid_payload(), SECRET, "HS384"),
    "algorithm none": jwt.encode(valid_payload(), None, algorithm="none"),
    "tampered payload": tampered_payload(),
    "tampered signature": tampered_signature(),
    "missing exp": without("exp"),
    "missing sub": without("sub"),
    "missing iat": without("iat"),
    "non-numeric subject": encode(valid_payload(sub="admin")),
    "numeric subject": encode(valid_payload(sub=7)),
    "issued in the future": encode(valid_payload(iat=NOW + 3600)),
}


def test_hash_is_argon2id_and_hides_the_password():
    password_hash = hash_password("urbangreen")

    assert password_hash.startswith("$argon2id$")
    assert "urbangreen" not in password_hash


def test_same_password_gets_a_different_hash_each_time():
    assert hash_password("urbangreen") != hash_password("urbangreen")


def test_verify_accepts_the_right_password_only():
    password_hash = hash_password("urbangreen")

    assert verify_password("urbangreen", password_hash) is True
    assert verify_password("Urbangreen", password_hash) is False
    assert verify_password("", password_hash) is False


@pytest.mark.parametrize("stored", ["", "urbangreen", "$argon2id$broken"])
def test_verify_rejects_a_value_that_is_not_a_valid_hash(stored):
    assert verify_password("urbangreen", stored) is False


def test_dummy_verification_runs_and_returns_nothing():
    assert verify_against_dummy_hash("urbangreen") is None


def test_token_roundtrip_returns_the_user_id():
    token = create_access_token(7, secret=SECRET, lifetime_seconds=600, now=NOW)

    assert decode_access_token(token, secret=SECRET) == 7


def test_token_carries_only_subject_and_times():
    token = create_access_token(7, secret=SECRET, lifetime_seconds=900, now=NOW)

    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims == {"sub": "7", "iat": NOW, "exp": NOW + 900}


@pytest.mark.parametrize("token", INVALID_TOKENS.values(), ids=INVALID_TOKENS.keys())
def test_invalid_tokens_are_rejected(token):
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret=SECRET)


def test_a_token_that_expired_is_rejected():
    token = create_access_token(7, secret=SECRET, lifetime_seconds=60, now=NOW - 3600)

    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret=SECRET)
