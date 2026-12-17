from pydantic import Field

from api.schemas.common import ResponseSchema


class Token(ResponseSchema):
    access_token: str = Field(
        description="Send it with every request as `Authorization: Bearer <token>`."
    )
    token_type: str = Field(default="bearer", examples=["bearer"])
    expires_in: int = Field(
        description="Seconds until the token expires.", examples=[900]
    )
