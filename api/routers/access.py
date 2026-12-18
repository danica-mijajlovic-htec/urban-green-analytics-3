"""Turns the permission matrix into a check on every route.

Each router is included in main.py with require(resource), so every
route it has, now or later, is checked without the route doing
anything. test_access_endpoints.py fails if a route under /v1 is
missing the check.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from api.exceptions import ForbiddenError
from api.routers.auth import get_current_user
from api.services.access import Action, CurrentUser, Resource

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
FORBIDDEN = "None of your roles allows this action on this resource."


def action_for(method: str) -> Action:
    """GET reads; POST, PATCH, PUT and DELETE write"""
    return Action.READ if method in READ_METHODS else Action.WRITE


def require(resource: Resource) -> Callable[..., CurrentUser]:
    def check(request: Request, user: CurrentUserDep) -> CurrentUser:
        if not user.can(resource, action_for(request.method)):
            raise ForbiddenError(FORBIDDEN)
        return user

    check.resource = resource
    return check
