from pydantic import BaseModel, Field

from api.schemas.common import ResponseSchema


class Token(ResponseSchema):
    access_token: str = Field(description="Send it as `Authorization: Bearer <token>`.")
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the token expires.")


class CurrentUser(BaseModel):
    id: int
