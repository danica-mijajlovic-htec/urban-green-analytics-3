from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, ConfigDict, Field, SecretStr, StringConstraints

from api.schemas.common import Id, RequestSchema, ResponseSchema, UpdateSchema
from api.schemas.pagination import PaginationParams


class RoleName(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    OPERATOR = "operator"


def _no_duplicates(ids: list[int]) -> list[int]:
    if len(ids) != len(set(ids)):
        raise ValueError("Farm ids must not repeat.")
    return ids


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
FarmIds = Annotated[list[Id], AfterValidator(_no_duplicates)]


class UserCreate(RequestSchema):
    # A password is taken exactly as typed, as login does.
    model_config = ConfigDict(str_strip_whitespace=False)

    email: Email
    full_name: FullName
    password: Password
    role: RoleName
    farm_ids: FarmIds = []


class UserRestore(RequestSchema):
    model_config = ConfigDict(str_strip_whitespace=False)

    password: Password
    role: RoleName
    farm_ids: FarmIds = []


class UserUpdate(UpdateSchema):
    role: RoleName | None = None
    farm_ids: FarmIds | None = None


class UserFilters(PaginationParams):
    role: RoleName | None = None
    farm_id: Id | None = None
    include_deleted: bool = False


class UserRead(ResponseSchema):
    id: int
    email: str
    full_name: str
    role: RoleName | None
    farm_ids: list[int]
    is_deleted: bool
    created_at: int
    updated_at: int
