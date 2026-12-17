from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pwdlib.exceptions import HashVerificationError, UnknownHashError

from api.config import Settings
from api.security import (
    DUMMY_HASH,
    JWT_ALGORITHM,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_uses_argon2id():
    password = "example-test-password"

    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password_hash != password
    assert password not in password_hash
    assert len(password_hash) <= 255


def test_hash_password_uses_random_salt():
    password = "example-test-password"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash
    assert verify_password(password, first_hash)
    assert verify_password(password, second_hash)


def test_verify_password_accepts_correct_password():
    password = "example-test-password"
    password_hash = hash_password(password)

    assert verify_password(password, password_hash) is True


@pytest.mark.parametrize(
    "wrong_password",
    ["wrong-password", "", "EXAMPLE-TEST-PASSWORD"],
)
def test_verify_password_rejects_wrong_password(wrong_password):
    password_hash = hash_password("example-test-password")

    assert verify_password(wrong_password, password_hash) is False


def test_hash_and_verify_unicode_password():
    password = "Lozinka-čćšđž-123!"
    password_hash = hash_password(password)

    assert verify_password(password, password_hash) is True


def test_verify_password_rejects_unknown_hash():
    with pytest.raises(UnknownHashError):
        verify_password("example-test-password", "invalid-hash")


def test_verify_password_rejects_malformed_argon2_hash():
    malformed_hash = "$argon2id$v=19$m=65536,t=3,p=4$invalid$invalid"

    with pytest.raises(HashVerificationError):
        verify_password("example-test-password", malformed_hash)


def test_dummy_hash_is_valid_argon2id_hash():
    assert DUMMY_HASH.startswith("$argon2id$")
    assert verify_password(
        "dummy-password-not-used-by-any-account",
        DUMMY_HASH,
    )


def test_dummy_hash_rejects_unrelated_password():
    assert verify_password("unrelated-password", DUMMY_HASH) is False


@pytest.fixture
def jwt_settings() -> Settings:
    return Settings(
        database_url="postgresql+psycopg://db/test",
        jwt_secret_key="a" * 64,
        jwt_access_token_expire_minutes=30,
    )


def make_signed_token(
    settings: Settings,
    **claims,
) -> str:
    now = datetime.now(UTC)

    payload = {
        "sub": "42",
        "iat": now,
        "exp": now + timedelta(minutes=30),
    }
    payload.update(claims)

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )


def test_create_access_token_contains_required_claims(jwt_settings):
    token = create_access_token(42, jwt_settings)

    payload = jwt.decode(
        token,
        jwt_settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
    )

    assert payload["sub"] == "42"
    assert isinstance(payload["iat"], int)
    assert isinstance(payload["exp"], int)
    assert payload["exp"] - payload["iat"] == 1800


def test_create_access_token_uses_configured_lifetime(jwt_settings):
    jwt_settings.jwt_access_token_expire_minutes = 15

    token = create_access_token(42, jwt_settings)

    payload = jwt.decode(
        token,
        jwt_settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
    )

    assert payload["exp"] - payload["iat"] == 900


def test_create_access_token_uses_hs256(jwt_settings):
    token = create_access_token(42, jwt_settings)

    assert jwt.get_unverified_header(token)["alg"] == "HS256"


@pytest.mark.parametrize("user_id", [1, 42, 2**63 - 1])
def test_decode_access_token_returns_user_id(jwt_settings, user_id):
    token = create_access_token(user_id, jwt_settings)

    result = decode_access_token(token, jwt_settings)

    assert result == user_id
    assert isinstance(result, int)


def test_decode_access_token_rejects_expired_token(jwt_settings):
    now = datetime.now(UTC)

    token = make_signed_token(
        jwt_settings,
        iat=now - timedelta(minutes=60),
        exp=now - timedelta(minutes=30),
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, jwt_settings)


@pytest.mark.parametrize(
    "token",
    ["", "invalid-token", "abc.def.ghi"],
)
def test_decode_access_token_rejects_malformed_token(jwt_settings, token):
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, jwt_settings)


def test_decode_access_token_rejects_wrong_signing_key(jwt_settings):
    other_settings = Settings(
        database_url="postgresql+psycopg://db/test",
        jwt_secret_key="b" * 64,
    )

    token = create_access_token(42, other_settings)

    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(token, jwt_settings)


def test_decode_access_token_rejects_tampered_payload(jwt_settings):
    original_token = create_access_token(42, jwt_settings)
    modified_token = create_access_token(1, jwt_settings)

    header, _, signature = original_token.split(".")
    _, modified_payload, _ = modified_token.split(".")

    tampered_token = f"{header}.{modified_payload}.{signature}"

    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(tampered_token, jwt_settings)


def test_decode_access_token_rejects_wrong_algorithm(jwt_settings):
    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": "42",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        jwt_settings.jwt_secret_key.get_secret_value(),
        algorithm="HS384",
    )

    with pytest.raises(jwt.InvalidAlgorithmError):
        decode_access_token(token, jwt_settings)


def test_decode_access_token_rejects_unsigned_token(jwt_settings):
    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": "42",
            "iat": now,
            "exp": now + timedelta(minutes=30),
        },
        key=None,
        algorithm="none",
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, jwt_settings)


@pytest.mark.parametrize("missing_claim", ["sub", "iat", "exp"])
def test_decode_access_token_requires_claims(jwt_settings, missing_claim):
    now = datetime.now(UTC)

    payload = {
        "sub": "42",
        "iat": now,
        "exp": now + timedelta(minutes=30),
    }
    del payload[missing_claim]

    token = jwt.encode(
        payload,
        jwt_settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token, jwt_settings)


@pytest.mark.parametrize(
    "subject",
    [
        "",
        "abc",
        "0",
        "-1",
        "3.14",
        " 42",
        "42 ",
        "٤٢",
        "9" * 20,
        str(2**63),
        42,
        None,
    ],
)
def test_decode_access_token_rejects_invalid_subject(jwt_settings, subject):
    token = make_signed_token(jwt_settings, sub=subject)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, jwt_settings)


def test_decode_access_token_rejects_future_issued_at(jwt_settings):
    now = datetime.now(UTC)

    token = make_signed_token(
        jwt_settings,
        iat=now + timedelta(minutes=10),
        exp=now + timedelta(minutes=40),
    )

    with pytest.raises(jwt.ImmatureSignatureError):
        decode_access_token(token, jwt_settings)


@pytest.mark.parametrize(
    "claims",
    [
        {"iat": []},
        {"exp": {}},
        {"iat": "invalid"},
        {"exp": "invalid"},
    ],
)
def test_decode_access_token_rejects_invalid_time_claims(jwt_settings, claims):
    token = make_signed_token(jwt_settings, **claims)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, jwt_settings)
