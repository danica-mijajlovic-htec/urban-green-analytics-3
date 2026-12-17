from typing import Literal

from pydantic import BaseModel, Field


class Token(BaseModel):
    access_token: str = Field(description="Send it as `Authorization: Berer <token>`.")
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds intil the token expires.")
