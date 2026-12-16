from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

BIGINT_MAX = 2**63 - 1

Id = Annotated[int, Field(ge=1, le=BIGINT_MAX)]


class RequestSchema(BaseModel):
    """Base for request bodies: strict about what the client sends."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UpdateSchema(RequestSchema):
    """Base for PATCH bodies: all fields optional, none nullable."""

    @model_validator(mode="after")
    def reject_empty_or_null(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to update.")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null.")
        return self


class ResponseSchema(BaseModel):
    """Base for response bodies: built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


INT32_MAX = 2**31 - 1

Int32Positive = Annotated[int, Field(gt=0, le=INT32_MAX)]
Number = Annotated[float, BeforeValidator(float)]

EpochSeconds = Annotated[int, Field(ge=0, le=BIGINT_MAX)]
