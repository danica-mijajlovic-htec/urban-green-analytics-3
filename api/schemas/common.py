from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

BIGINT_MAX = 2**63 - 1
INT_MAX = 2**31 - 1
RowId = Annotated[int, Field(gt=0, le=BIGINT_MAX)]
PathId = Annotated[int, Path(gt=0, le=BIGINT_MAX)]


class NamedRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class PageParams(BaseModel):
    limit: int = Field(25, ge=1, le=100, description="Maximum items to return")
    offset: int = Field(0, ge=0, description="Number of items to skip")


class Page[T](BaseModel):
    items: list[T]
    total: int = Field(description="Number of matching items across all pages")
    limit: int
    offset: int


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    code: str = Field(examples=["not_found"])
    message: str = Field(examples=["Farm 7 not found"])
    details: list[ErrorDetail] | None = None
