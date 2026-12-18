from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from api.config import Settings, get_settings
from api.data_access.auth import AuthRepository, get_auth_repository
from api.schemas.auth import TokenResponse
from api.schemas.errors import ErrorResponse
from api.security import create_access_token
from api.services.auth import authenticate_user

router = APIRouter(tags=["authentication"])


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
    },
)
def login(
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    repository: Annotated[AuthRepository, Depends(get_auth_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    user = authenticate_user(
        repository,
        form.username,
        form.password,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return TokenResponse(access_token=create_access_token(user.id, settings))
