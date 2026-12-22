from enum import StrEnum
from typing import Annotated

from pydantic import ConfigDict, Field, SecretStr, StringConstraints

from api.schemas.common import Id, RequestSchema, ResponseSchema, UpdateSchema
from api.schemas.pagination import PaginationParams


class RoleName(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"


Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]
FullName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
Password = Annotated[SecretStr, Field(min_length=8, max_length=128)]


class FarmAssignment(RequestSchema):
    role: RoleName
    farm_id: Id | None = None


class UserCreate(RequestSchema):
    model_config = ConfigDict(str_strip_whitespace=False)

    email: Email
    full_name: FullName
    password: Password
    assignments: list[FarmAssignment]


class UserRestore(RequestSchema):
    model_config = ConfigDict(str_strip_whitespace=False)

    password: Password
    assignments: list[FarmAssignment]


class UserUpdate(UpdateSchema):
    assignments: list[FarmAssignment] | None = None


class UserFilters(PaginationParams):
    role: RoleName | None = None
    farm_id: Id | None = None
    include_deleted: bool = False


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    assignments: list[FarmAssignment]
    is_deleted: bool
    created_at: int
    updated_at: int
