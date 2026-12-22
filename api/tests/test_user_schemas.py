import pytest
from pydantic import ValidationError

from api.schemas.users import UserCreate, UserRead, UserUpdate

PASSWORD = "GreenAnalytics2026!"


@pytest.fixture
def payload():
    return {
        "email": "Sandra@Example.com",
        "full_name": "Sandra Bubanja",
        "password": PASSWORD,
        "permissions": [
            {"role": "manager", "farm_id": 1},
            {"role": "operator", "farm_id": 2},
        ],
    }


def test_user_create_normalizes_email(payload):
    user = UserCreate.model_validate(payload)

    assert user.email == "sandra@example.com"


def test_user_create_strips_full_name(payload):
    payload["full_name"] = "  Sandra Bubanja  "

    user = UserCreate.model_validate(payload)

    assert user.full_name == "Sandra Bubanja"


def test_password_preserves_whitespace(payload):
    payload["password"] = f" {PASSWORD} "

    user = UserCreate.model_validate(payload)

    assert user.password.get_secret_value() == payload["password"]


def test_password_is_hidden_in_repr(payload):
    user = UserCreate.model_validate(payload)

    assert PASSWORD not in repr(user)


@pytest.mark.parametrize(
    "password",
    [
        "",
        "Green1!",
        "a" * 14,
        "a" * 129,
    ],
)
def test_invalid_password_length_is_rejected(payload, password):
    payload["password"] = password

    with pytest.raises(ValidationError):
        UserCreate.model_validate(payload)


@pytest.mark.parametrize(
    "password",
    [
        "a" * 15,
        "a" * 128,
        "greenanalytics2026!",
        "GREENANALYTICS2026!",
        "GreenAnalytics2026",
        "GreenAnalyticsFarm!",
        "green farms grow fresh vegetables",
        "zelena polja i sveže povrće",
    ],
)
def test_password_does_not_require_character_composition(payload, password):
    payload["password"] = password

    user = UserCreate.model_validate(payload)

    assert user.password.get_secret_value() == password


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "invalid-email"),
        ("full_name", "   "),
        ("full_name", "a" * 151),
        ("permissions", []),
        ("permissions", [{"role": "unknown", "farm_id": 1}]),
        ("permissions", [{"role": "manager", "farm_id": 0}]),
        ("permissions", [{"role": "manager", "farm_id": -1}]),
    ],
)
def test_invalid_user_create(payload, field, value):
    payload[field] = value

    with pytest.raises(ValidationError):
        UserCreate.model_validate(payload)


def test_unknown_fields_are_rejected(payload):
    payload["is_deleted"] = True

    with pytest.raises(ValidationError):
        UserCreate.model_validate(payload)


def test_admin_can_have_null_farm(payload):
    payload["permissions"] = [
        {"role": "admin", "farm_id": None},
    ]

    user = UserCreate.model_validate(payload)

    assert user.permissions[0].farm_id is None


def test_user_update_accepts_new_permissions():
    user = UserUpdate.model_validate(
        {"permissions": [{"role": "operator", "farm_id": 3}]}
    )

    assert user.permissions[0].farm_id == 3


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"permissions": None},
        {"permissions": []},
        {"permissions": [], "password": PASSWORD},
    ],
)
def test_invalid_user_update(data):
    with pytest.raises(ValidationError):
        UserUpdate.model_validate(data)


def test_user_read_excludes_sensitive_fields(payload):
    user = UserRead.model_validate(
        {
            **payload,
            "id": 1,
            "password_hash": "example-password-hash",
            "created_at": 1000,
            "updated_at": 1000,
        }
    )

    result = user.model_dump()

    assert "password" not in result
    assert "password_hash" not in result
