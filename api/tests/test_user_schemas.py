import pytest
from pydantic import ValidationError

from api.schemas.users import UserCreate, UserReactivate, UserRead, UserUpdate

PASSWORD = "a long passphrase for mira"


def create(**changes) -> UserCreate:
    values = {
        "email": "mira@example.com",
        "full_name": "Mira",
        "password": PASSWORD,
        "assignments": [{"role": "operator", "farm_ids": [35]}],
    }
    return UserCreate(**{**values, **changes})


@pytest.mark.parametrize(
    "assignments",
    [
        [{"role": "admin"}],
        [{"role": "manager", "farm_ids": [35]}],
        [{"role": "manager", "farm_ids": [35, 36]}],
        [{"role": "operator", "farm_ids": [35]}],
        [
            {"role": "manager", "farm_ids": [35, 36]},
            {"role": "operator", "farm_ids": [37]},
        ],
    ],
)
def test_valid_assignments(assignments):
    assert create(assignments=assignments).assignments


@pytest.mark.parametrize(
    ("assignments", "message"),
    [
        ([], "at least one role"),
        ([{"role": "admin", "farm_ids": [35]}], "An admin has no farms"),
        ([{"role": "manager"}], "at least one farm"),
        ([{"role": "operator"}], "exactly one farm"),
        ([{"role": "operator", "farm_ids": [35, 36]}], "exactly one farm"),
        ([{"role": "manager", "farm_ids": [35, 35]}], "listed twice"),
        (
            [
                {"role": "manager", "farm_ids": [35]},
                {"role": "manager", "farm_ids": [36]},
            ],
            "Each role is listed once",
        ),
        (
            [{"role": "admin"}, {"role": "operator", "farm_ids": [35]}],
            "no other role",
        ),
        (
            [
                {"role": "manager", "farm_ids": [35]},
                {"role": "operator", "farm_ids": [35]},
            ],
            "one role on a farm",
        ),
        ([{"role": "owner"}], "Input should be"),
    ],
)
def test_invalid_assignments(assignments, message):
    with pytest.raises(ValidationError, match=message):
        create(assignments=assignments)


@pytest.mark.parametrize("password", ["x" * 14, "x" * 129])
def test_a_password_must_be_15_to_128_characters(password):
    with pytest.raises(ValidationError):
        create(password=password)


def test_a_password_is_kept_exactly_as_sent():
    password = " a long passphrase with spaces "

    assert create(password=password).password == password
    reactivate = UserReactivate(password=password, assignments=[{"role": "admin"}])
    assert reactivate.password == password


def test_the_email_is_trimmed_and_lowered():
    assert create(email="  Mira@Example.COM ").email == "mira@example.com"


@pytest.mark.parametrize("email", ["not-an-email", "mira@", ""])
def test_an_invalid_email_is_refused(email):
    with pytest.raises(ValidationError):
        create(email=email)


def test_unknown_fields_are_refused():
    with pytest.raises(ValidationError):
        create(password_hash="$argon2id$...")


def test_an_update_needs_at_least_one_field():
    with pytest.raises(ValidationError):
        UserUpdate()


def test_an_update_checks_assignments_too():
    with pytest.raises(ValidationError, match="exactly one farm"):
        UserUpdate(assignments=[{"role": "operator", "farm_ids": [35, 36]}])


def test_the_read_model_has_no_password_fields():
    fields = set(UserRead.model_fields)

    assert not {field for field in fields if "password" in field}
