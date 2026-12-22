from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints

from api.schemas.common import Id, RequestSchema, ResponseSchema
from api.services.assignments import Role
from api.services.emails import normalize_email

Email = Annotated[
    str,
    Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    AfterValidator(normalize_email),
]

# Never trimmed: what the person typed is what gets hashed.
Password = Annotated[
    str, StringConstraints(strip_whitespace=False, min_length=15, max_length=128)
]


class RoleAssignment(RequestSchema):
    """A role and the farms it applies to."""

    role: Role
    farm_ids: list[Id] = Field(default_factory=list)


class Assignments(RequestSchema):
    # What a user may do: each role appears once, with its own farms.

    assignments: list[RoleAssignment] = Field(min_length=1)


class UserCreate(Assignments):
    email: Email
    full_name: Annotated[str, Field(min_length=1, max_length=150)]
    password: Password


class RoleAssignmentRead(ResponseSchema):
    role: Role
    farm_ids: list[int]


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    assignments: list[RoleAssignmentRead]
    created_at: int
    updated_at: int
