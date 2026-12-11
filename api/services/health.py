"""Logic of the health check."""

import logging
from dataclasses import dataclass
from typing import Protocol

from api.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)


class HealthRepository(Protocol):
    """What the service needs from the data-access layer."""

    def ping(self) -> None:
        """Return if the database answers, raise if it does not."""
        ...


@dataclass(frozen=True)
class HealthReport:
    """Outcome of one health check."""

    database_up: bool


class HealthService:
    """Decides what the state of the database means for the API."""

    def __init__(self, repository: HealthRepository) -> None:
        self._repository = repository

    def check(self) -> HealthReport:
        """Check the database and report the result."""
        try:
            self._repository.ping()
        except DatabaseUnavailableError:
            # exc_info adds the chained cause (wrong password, wrong
            # host, database down), which is the part worth reading.
            logger.error("Database health check failed", exc_info=True)
            return HealthReport(database_up=False)
        return HealthReport(database_up=True)
