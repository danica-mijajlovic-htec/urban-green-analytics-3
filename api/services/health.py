"""Business logic of the health check."""

import logging
from typing import Annotated

from fastapi import Depends

from api.repositories.health import (
    DatabaseUnavailableError,
    HealthRepository,
    get_health_repository,
)
from api.schemas.health import HealthRead

logger = logging.getLogger(__name__)


class HealthService:
    """Decides whether the API is healthy."""

    def __init__(self, repository: HealthRepository) -> None:
        self._repository = repository

    def check(self) -> HealthRead:
        """Report the database as up if it answers, else as down."""
        try:
            self._repository.ping()
        except DatabaseUnavailableError as error:
            logger.warning(
                "Database is unreachable: %s", error.__cause__, exc_info=error
            )
            return HealthRead(status="error", database="down")
        return HealthRead(status="ok", database="up")


def get_health_service(
    repository: Annotated[HealthRepository, Depends(get_health_repository)],
) -> HealthService:
    return HealthService(repository)
