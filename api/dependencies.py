"""Dependencies that FastAPI builds for each request.

Routers ask for a service, the service gets a repository, and the
repository gets the request's session. Tests replace the repository
with a fake through app.dependency_overrides.
"""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from api.repositories.health import SqlHealthRepository
from api.services.health import HealthRepository, HealthService


def get_session(request: Request) -> Iterator[Session]:
    """Open one session for this request and close it afterwards.

    Closing rolls back anything that was not committed, so a failed
    request never leaves a half-finished transaction behind.
    """
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session


def get_health_repository(
    session: Annotated[Session, Depends(get_session)],
) -> HealthRepository:
    """Build the data-access object for the health check."""
    return SqlHealthRepository(session)


def get_health_service(
    repository: Annotated[HealthRepository, Depends(get_health_repository)],
) -> HealthService:
    """Build the service that the health router uses."""
    return HealthService(repository)
