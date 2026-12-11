from typing import Protocol

from app.schemas.health import HealthResponse


class DatabaseCheck(Protocol):
    def is_database_reachable(self):
        pass


def check_health(database: DatabaseCheck):
    if database.is_database_reachable():
        return HealthResponse(status="ok", database="reachable")
    return HealthResponse(status="unavailable", database="unreachable")
