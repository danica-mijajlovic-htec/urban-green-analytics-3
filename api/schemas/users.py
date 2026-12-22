from typing import Annotated, Literal

from pydantic import BeforeValidator, ConfigDict, Field, field_validator

from api.schemas.common import Id, RequestSchema, ResponseSchema
from api.schemas.pagination import PaginationParams

RoleName = Literal["admin", "manager", "operator"]

# Something@something.something, without spaces. The real check is
# that the person can log in with it.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def reject_outer_spaces(password: object) -> object:
    # Runs before the request schema strips spaces. A stripped
    # password would never match at login.
    if isinstance(password, str) and password != password.strip():
        raise ValueError("The password can't start or end with a space.")
    return password


Password = Annotated[
    str, BeforeValidator(reject_outer_spaces), Field(min_length=15, max_length=128)
]


class Grant(RequestSchema):
    """One role on one farm. An admin has no farm."""

    role: RoleName
    farm_id: Id | None = Field(default=None, description="Empty for an admin.")


class GrantRead(ResponseSchema):
    role: str
    farm_id: int | None


class UserCreate(RequestSchema):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "new.operator@urbangreen.de",
                    "full_name": "New Operator",
                    "password": "a-long-first-password",
                    "grants": [{"role": "operator", "farm_id": 1}],
                }
            ]
        }
    )

    email: str = Field(
        max_length=254,
        pattern=EMAIL_PATTERN,
        description="Used to log in. Stored in lowercase.",
    )

    full_name: str = Field(min_length=1, max_length=150)
    password: Password
    grants: list[Grant] = Field(min_length=1, description="Roles and farms.")

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, email: str) -> str:
        return email.lower()


class GrantsUpdate(RequestSchema):
    """Replaces all of user's roles and farms."""

    grants: list[Grant] = Field(min_length=1)


class UserReactivate(RequestSchema):
    """A new password and new roles for a returning user."""

    password: Password
    grants: list[Grant] = Field(min_length=1)


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    is_deleted: bool = Field(description="True once the account is deactivated.")
    grants: list[GrantRead]
    created_at: int = Field(description="UTC epoch seconds.")
    updated_at: int = Field(description="UTC epoch seconds.")


class UserFilters(PaginationParams):
    deactivated: bool = Field(
        default=False, description="List deactivated accounts instead of active ones."
    )
