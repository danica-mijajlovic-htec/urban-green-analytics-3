from string import punctuation
from typing import Annotated, Literal

from pydantic import (
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
)

from api.email_utils import normalize_email
from api.schemas.common import Id, RequestSchema, ResponseSchema

type RoleName = Literal["admin", "manager", "operator"]


class PermissionAssignment(RequestSchema):
    role: RoleName
    farm_id: Id | None


class UserCreate(RequestSchema):
    model_config = ConfigDict(str_strip_whitespace=False)

    email: EmailStr
    full_name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=150,
        ),
    ]
    password: SecretStr = Field(min_length=15, max_length=128)
    permissions: list[PermissionAssignment] = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email(cls, email: str) -> str:
        normalized = normalize_email(email)

        if len(normalized) > 254:
            raise ValueError("Email cannot exceed 254 characters.")

        return normalized

    @field_validator("password")
    @classmethod
    def validate_password(cls, password: SecretStr) -> SecretStr:
        value = password.get_secret_value()

        if not any(char.islower() for char in value):
            raise ValueError("Password must contain a lowercase letter.")

        if not any(char.isupper() for char in value):
            raise ValueError("Password must contain an uppercase letter.")

        if not any(char.isdecimal() for char in value):
            raise ValueError("Password must contain a digit.")

        if not any(char in punctuation for char in value):
            raise ValueError("Password must contain a special character.")

        return password


class UserUpdate(RequestSchema):
    permissions: list[PermissionAssignment] = Field(min_length=1)


class PermissionRead(ResponseSchema):
    role: RoleName
    farm_id: int | None


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    permissions: list[PermissionRead]
    created_at: int
    updated_at: int
