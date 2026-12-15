from pydantic import BaseModel, Field


class FieldError(BaseModel):
    field: str = Field(examples=["body.name"])
    message: str = Field(examples=["String should have at least 1 character"])


class ProblemDetails(BaseModel):
    type: str = Field(examples=["about:blank"])
    title: str = Field(examples=["Resource not found"])
    status: int = Field(examples=[404])
    detail: str = Field(examples=["Farm 7 does not exist."])
    instance: str = Field(examples=["/v1/farms/7"])
    errors: list[FieldError] | None = Field(
        default=None, description="Only for invalid requests: which fields."
    )


def _problem(description: str, example: dict[str, object]) -> dict[str, object]:
    return {
        "model": ProblemDetails,
        "description": description,
        "content": {"application/problem+json": {"example": example}},
    }


NOT_FOUND = {
    404: _problem(
        "No such resource, or it was deleted.",
        {
            "type": "about:blank",
            "title": "Resource not found",
            "status": 404,
            "detail": "Farm 7 does not exist.",
            "instance": "/v1/farms/7",
        },
    )
}
CONFLICT = {
    409: _problem(
        "The name or serial number is already taken.",
        {
            "type": "about:blank",
            "title": "Conflict",
            "status": 409,
            "detail": "A farm with this name already exists.",
            "instance": "/v1/farms",
        },
    )
}
INVALID = {
    422: _problem(
        "Invalid fields, or a reference that does not exist.",
        {
            "type": "about:blank",
            "title": "Invalid request",
            "status": 422,
            "detail": "The request has invalid fields.",
            "instance": "/v1/farms",
            "errors": [
                {
                    "field": "body.latitude",
                    "message": "Input should be less than or equal to 90",
                }
            ],
        },
    )
}
