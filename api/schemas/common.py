from datetime import UTC, datetime
from typing import Annotated

from fastapi import Path, Query
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MAX_ID = 2**63 - 1  # largest value a Postgres BIGINT can hold

Id = Annotated[int, Field(gt=0, le=MAX_ID)]
PathId = Annotated[int, Path(gt=0, le=MAX_ID)]
QueryId = Annotated[int | None, Query(gt=0, le=MAX_ID)]


def _from_epoch(value: object):
    if isinstance(value, int):
        return datetime.fromtimestamp(value, tz=UTC)
    return value


Timestamp = Annotated[
    datetime,
    BeforeValidator(_from_epoch),
    Field(description="UTC time in ISO 8601 format", examples=["2025-12-14T12:42:00Z"]),
]

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class ErrorDetail(BaseModel):
    field: str | None = Field(
        default=None,
        description="The input that caused the error, if any.",
        examples=["location.latitude"],
    )
    message: str = Field(examples=["Input should be less than or equal to 90"])


class ErrorBody(BaseModel):
    code: str = Field(
        description="Stable, machine-readable error code", examples=["not_found"]
    )
    message: str = Field(
        description="Human-readable explanation.", examples=["Farm 999 not found."]
    )
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Shape of every error the API returns"""

    error: ErrorBody


class Page[ItemT](BaseModel):
    """One page of a list of items"""

    items: list[ItemT]
    total: int = Field(description="Number of matching items on all pages")
    limit: int = Field(description="Maximum number of items per page")
    offset: int = Field(description="Number of items skipped")


class PatchModel(BaseModel):
    """Base for PATCH bodies: unknown fields and nulls are rejected"""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _reject_nulls(self):
        nulls = sorted(
            name for name in self.model_fields_set if getattr(self, name) is None
        )
        if nulls:
            raise ValueError(f"Fields cannot be null: {', '.join(nulls)}")
        return self
