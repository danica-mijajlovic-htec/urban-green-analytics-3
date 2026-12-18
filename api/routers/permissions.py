from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from api.authorization import Access, Principal
from api.exceptions import ForbiddenError
from api.routers.auth import get_current_user

READ_METHODS = {"GET", "HEAD", "OPTIONS"}

CurrentPrincipal = Annotated[Principal, Depends(get_current_user)]


def allow(resource: str) -> Callable[..., Principal]:
    """Let a request through only if one of the caller's roles may
    read (GET) or write (anything else) `resource`."""

    def check(request: Request, principal: CurrentPrincipal) -> Principal:
        needed = Access.READ if request.method in READ_METHODS else Access.WRITE
        if not principal.may(resource, needed):
            raise ForbiddenError("Your roles don't allow this action.")
        return principal

    return check
