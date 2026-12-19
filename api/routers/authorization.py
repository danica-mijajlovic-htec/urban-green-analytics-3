from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request

from api.authorization_types import FarmScope
from api.data_access.users import UserRepository, get_user_repository
from api.exceptions import ForbiddenError
from api.models import User
from api.routers.auth import get_current_user
from api.services.authorization import (
    Action,
    AuthorizationContext,
    Resource,
)

REQUIREMENT_ATTRIBUTE = "__authorization_requirement__"


@dataclass(frozen=True, slots=True)
class AuthorizationRequirement:
    resource: Resource
    action: Action


def requires[F: Callable[..., Any]](
    resource: Resource,
    action: Action,
) -> Callable[[F], F]:
    """Declare the authorization requirement of an endpoint."""

    def decorate(endpoint: F) -> F:
        setattr(
            endpoint,
            REQUIREMENT_ATTRIBUTE,
            AuthorizationRequirement(resource, action),
        )
        return endpoint

    return decorate


def get_requirement(
    endpoint: object,
) -> AuthorizationRequirement | None:
    requirement = getattr(
        endpoint,
        REQUIREMENT_ATTRIBUTE,
        None,
    )

    if isinstance(requirement, AuthorizationRequirement):
        return requirement

    return None


def get_authorization_context(
    user: Annotated[User, Depends(get_current_user)],
    repository: Annotated[
        UserRepository,
        Depends(get_user_repository),
    ],
) -> AuthorizationContext:
    """Load the permissions of the authenticated user."""
    return AuthorizationContext(grants=repository.list_permission_grants(user.id))


ContextDep = Annotated[
    AuthorizationContext,
    Depends(get_authorization_context),
]


def get_request_scope(
    request: Request,
    context: ContextDep,
) -> FarmScope:
    """Enforce the endpoint's authorization requirement."""
    endpoint = request.scope.get("endpoint")
    requirement = get_requirement(endpoint)

    if requirement is None:
        raise ForbiddenError("Access denied.")

    return context.scope_for(
        requirement.resource,
        requirement.action,
    )


ScopeDep = Annotated[FarmScope, Depends(get_request_scope)]
