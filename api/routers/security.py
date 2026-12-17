from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from api.config import get_settings
from api.exceptions import UnauthorizedError
from api.services.auth import INVALID_TOKEN, read_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/login", auto_error=False)


def get_current_user_id(token: Annotated[str | None, Depends(oauth2_scheme)]) -> int:
    if token is None:
        raise UnauthorizedError(INVALID_TOKEN)
    return read_access_token(token, get_settings().jwt_secret)
