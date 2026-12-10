from typing import Annotated

from fastapi import Depends

from api.repositories.health import (
    DatabaseUnavailableError,
    HealthRepository,
    get_health_repository,
)
from api.schemas.health import HealthRead


class HealthService:
    def __init__(self, repository: HealthRepository) -> None:
        self._repository = repository

    def check(self) -> HealthRead:
        try:
            self._repository.ping()
        except DatabaseUnavailableError:
            return HealthRead(status="error", database="down")
        return HealthRead(status="ok", database="up")


def get_health_service(
    repository: Annotated[HealthRepository, Depends(get_health_repository)],
) -> HealthService:
    return HealthService(repository)
