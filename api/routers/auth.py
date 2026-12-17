from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from api.dependencies import get_auth_service
from api.schemas.auth import TokenResponse
from api.schemas.errors import error_responses
from api.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in",
    responses=error_responses(401, 422),
)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: Annotated[AuthService, Depends(get_auth_service)],
):
    """Exchange an email and a password for a signed token.

    Send the email as `username`, in a form, not as JSON. The
    Authorize button does exactly that. Then send the token as
    `Authorization: Bearer <token>`. It expires after `expires_in`
    seconds.
    """
    return service.login(form.username, form.password)
