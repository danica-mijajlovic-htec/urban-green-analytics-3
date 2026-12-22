import pytest
from pydantic import ValidationError

from api.schemas.users import UserCreate

VALID = {
    "email": "max@example.com",
    "full_name": "Max Muster",
    "password": "a" * 15,
    "assignments": [{"role": "operator", "farm_ids": [1]}],
}


def make(**changes):
    return UserCreate(**{**VALID, **changes})


def test_email_is_trimmed_and_lowercased():
    assert make(email="  Max.Muster@Example.DE ").email == "max.muster@example.de"


@pytest.mark.parametrize(
    "email",
    ["max.example.com", "max@example", "max muster@example.com", "x" * 250 + "@a.de"],
)
def test_bad_emails_are_rejected(email):
    with pytest.raises(ValidationError):
        make(email=email)


@pytest.mark.parametrize("length", [14, 129])
def test_passwords_outside_the_length_limits_are_rejected(length):
    with pytest.raises(ValidationError):
        make(password="a" * length)


@pytest.mark.parametrize("length", [15, 128])
def test_passwords_at_the_length_limits_are_accepted(length):
    assert make(password="a" * length).password == "a" * length


def test_password_is_kept_exactly_as_typed():
    assert make(password="a" * 13 + "  ").password == "a" * 13 + "  "


@pytest.mark.parametrize("name", ["   ", "x" * 151])
def test_bad_names_are_rejected(name):
    with pytest.raises(ValidationError):
        make(full_name=name)


def test_a_user_needs_at_least_one_assignment():
    with pytest.raises(ValidationError):
        make(assignments=[])


def test_unknown_role_is_rejected():
    with pytest.raises(ValidationError):
        make(assignments=[{"role": "boss", "farm_ids": []}])


def test_farm_ids_must_be_positive():
    with pytest.raises(ValidationError):
        make(assignments=[{"role": "operator", "farm_ids": [0]}])


def test_farm_ids_default_to_empty():
    created = make(assignments=[{"role": "admin"}])

    assert created.assignments[0].farm_ids == []


def test_fields_the_client_must_not_set_are_rejected():
    with pytest.raises(ValidationError):
        make(is_deleted=True)
