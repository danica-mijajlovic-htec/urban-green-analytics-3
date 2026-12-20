"""Authorization at the HTTP edge.

Every route under /v1 has to be made with authorized_router(). That
gives the route a resource (from its router) and an action (from its
HTTP method). get_access is a dependency of all of /v1, so each request
asks the matrix before the endpoint runs.

A route made any other way has no rule. get_access refuses it with a
500, so a forgotten rule shows up at once and never as open access.
"""

from typing import Annotated, Any, ClassVar

from fastapi import APIRouter, Depends, Request
from fastapi.routing import APIRoute

from api.authorization import Access, Action, Principal, Resource
from api.routers.auth import ServiceDep, get_current_user

METHOD_ACTIONS = {
    "GET": Action.READ,
    "POST": Action.CREATE,
    "PUT": Action.UPDATE,
    "PATCH": Action.UPDATE,
    "DELETE": Action.DELETE,
}


class AuthorizedRoute(APIRoute):
    """A route that knows which resource and action it stands for."""

    resource: ClassVar[Resource]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        methods = sorted(self.methods)
        if len(methods) != 1 or methods[0] not in METHOD_ACTIONS:
            raise ValueError(
                f"{self.path}: a route needs exactly one of "
                f"{sorted(METHOD_ACTIONS)}, got {methods}."
            )
        self.action = METHOD_ACTIONS[methods[0]]


def authorized_router(resource: Resource, **kwargs: Any) -> APIRouter:
    """A router whose routes are all checked against the matrix."""
    # The resource lives in the class, so it survives include_router,
    # which copies a route by calling its class again.
    route_class = type(
        f"{resource.name.title()}Route",
        (AuthorizedRoute,),
        {"resource": resource},
    )
    return APIRouter(route_class=route_class, **kwargs)


def get_principal(
    user: Annotated[Any, Depends(get_current_user)], service: ServiceDep
) -> Principal:
    return service.principal_for(user)


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def get_access(request: Request, principal: PrincipalDep) -> Access:
    """Check the matrix for this route, return the allowed farms."""
    route = request.scope.get("route")
    if not isinstance(route, AuthorizedRoute):
        raise RuntimeError(
            f"{request.method} {request.url.path} has no permission rule. "
            "Make its router with authorized_router()."
        )
    return principal.require(route.resource, route.action)


AccessDep = Annotated[Access, Depends(get_access)]
