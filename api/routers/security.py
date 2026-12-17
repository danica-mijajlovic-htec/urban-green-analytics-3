from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from api.config import Settings, get_settings
from api.exceptions import UnauthorizedError
from api.schemas.auth import CurrentUser
from api.services.security import read_user_id

# auto_error is off (a missing token uses with our custom 401)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/login", auto_error=False)


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CurrentUser:
    user_id = None
    if token:
        user_id = read_user_id(token, settings.jwt_secret.get_secret_value())
    if user_id is None:
        raise UnauthorizedError("Missing, invalid or expired token.")
    return CurrentUser(id=user_id)
