from typing import Literal

from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    """What a client gets back after logging in."""

    access_token: str = Field(
        description="Signed token. Send it as `Authorization: Bearer`."
    )
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(
        description="Seconds until the token expires.", examples=[1800]
    )
