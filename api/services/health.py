import logging
from typing import Annotated

from fastapi import Depends
from sqlalchemy.exc import SQLAlchemyError

from api.repositories.health import HealthRepository, get_health_repository

logger = logging.getLogger(__name__)


class HealthService:
    def __init__(self, health_repository: HealthRepository):
        self.health_repository = health_repository

    def is_database_up(self) -> bool:
        try:
            self.health_repository.ping()
            return True
        except SQLAlchemyError:
            logger.exception("Database health check failed")
            return False


def get_health_service(
    service: Annotated[HealthRepository, Depends(get_health_repository)],
) -> HealthService:
    return HealthService(service)
