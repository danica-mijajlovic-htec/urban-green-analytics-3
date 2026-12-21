from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    model_validator,
)

from api.schemas.common import Id, RequestSchema, ResponseSchema, UpdateSchema
from api.schemas.pagination import PaginationParams

Role = Literal["admin", "manager", "operator"]

# Passwords are kept exactly as sent: OWASP asks to allow every
# character, spaces included, and never to change or cut them.
Password = Annotated[
    str,
    Field(
        min_length=15,
        max_length=128,
        description="15 to 128 characters, any characters, no other rules.",
    ),
]
# Emails are compared in lower case, so they are stored that way.
Email = Annotated[
    EmailStr,
    BeforeValidator(lambda value: value.strip() if isinstance(value, str) else value),
    AfterValidator(str.lower),
]
FullName = Annotated[
    str,
    BeforeValidator(lambda value: value.strip() if isinstance(value, str) else value),
    Field(min_length=1, max_length=150),
]


class Assignment(RequestSchema):
    role: Role
    farm_ids: list[Id] = Field(default_factory=list)

    @model_validator(mode="after")
    def farms_fit_the_role(self) -> Self:
        count = len(self.farm_ids)
        if len(set(self.farm_ids)) != count:
            raise ValueError("A farm is listed twice.")
        if self.role == "admin" and count:
            raise ValueError("An admin has no farms.")
        if self.role == "manager" and not count:
            raise ValueError("A manager has at least one farm.")
        if self.role == "operator" and count != 1:
            raise ValueError("An operator has exactly one farm.")
        return self


def _check_assignments(assignments: list[Assignment]) -> list[Assignment]:
    roles = [assignment.role for assignment in assignments]
    farms = [farm for assignment in assignments for farm in assignment.farm_ids]
    if not roles:
        raise ValueError("A user needs at least one role.")
    if len(set(roles)) != len(roles):
        raise ValueError("Each role is listed once, with all its farms.")
    if "admin" in roles and len(roles) > 1:
        raise ValueError("An admin has no other role.")
    if len(set(farms)) != len(farms):
        raise ValueError("A user has only one role on a farm.")
    return assignments


Assignments = Annotated[list[Assignment], AfterValidator(_check_assignments)]


class UserCreate(RequestSchema):
    model_config = ConfigDict(
        str_strip_whitespace=False,
        json_schema_extra={
            "examples": [
                {
                    "email": "mira.horvat@urbangreen.de",
                    "full_name": "Mira Horvat",
                    "password": "a long passphrase for mira",
                    "assignments": [
                        {"role": "manager", "farm_ids": [35, 36]},
                        {"role": "operator", "farm_ids": [37]},
                    ],
                }
            ]
        },
    )

    email: Email
    full_name: FullName
    password: Password
    assignments: Assignments


class UserUpdate(UpdateSchema):
    full_name: FullName | None = None
    assignments: Assignments | None = None


class UserReactivate(RequestSchema):
    model_config = ConfigDict(str_strip_whitespace=False)

    password: Password
    assignments: Assignments


class AssignmentRead(ResponseSchema):
    role: Role
    farm_ids: list[int]


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    assignments: list[AssignmentRead]
    created_at: int
    updated_at: int


class UserFilters(PaginationParams):
    deactivated: bool = Field(
        default=False,
        description="List deactivated users instead of active ones.",
    )
