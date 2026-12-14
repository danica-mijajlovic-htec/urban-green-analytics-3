"""Health check tests, from HTTP to the service, without a DB."""

import logging

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.repositories.health import DatabaseUnavailableError, get_health_repository
from api.schemas.health import HealthRead
from api.services.health import HealthService

CAUSE = "connection refused"


class FakeHealthRepository:
    """Fake HealthRepository that counts how often it was pinged."""

    def __init__(self, database_up: bool) -> None:
        self.database_up = database_up
        self.pings = 0

    def ping(self) -> None:
        self.pings += 1
        if not self.database_up:
            raise DatabaseUnavailableError from ConnectionError(CAUSE)


def use_fake_repository(repository: FakeHealthRepository) -> None:
    app.dependency_overrides[get_health_repository] = lambda: repository


# Router: the whole request, with only the repository replaced.


def test_health_returns_200_when_database_is_up(client: TestClient) -> None:
    repository = FakeHealthRepository(database_up=True)
    use_fake_repository(repository)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}
    assert repository.pings == 1


def test_health_returns_503_when_database_is_down(client: TestClient) -> None:
    repository = FakeHealthRepository(database_up=False)
    use_fake_repository(repository)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "down"}
    assert repository.pings == 1


# Service: the decision on its own, without HTTP.


def test_check_reports_database_up_when_ping_succeeds() -> None:
    repository = FakeHealthRepository(database_up=True)

    result = HealthService(repository).check()

    assert result == HealthRead(status="ok", database="up")
    assert repository.pings == 1


def test_check_reports_database_down_when_ping_fails() -> None:
    repository = FakeHealthRepository(database_up=False)

    result = HealthService(repository).check()

    assert result == HealthRead(status="error", database="down")
    assert repository.pings == 1


def test_check_logs_why_the_database_is_down(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repository = FakeHealthRepository(database_up=False)

    with caplog.at_level(logging.WARNING, logger="api.services.health"):
        HealthService(repository).check()

    assert "Database is unreachable" in caplog.text
    assert CAUSE in caplog.text


def test_check_does_not_log_when_database_is_up(
    caplog: pytest.LogCaptureFixture,
) -> None:
    repository = FakeHealthRepository(database_up=True)

    with caplog.at_level(logging.WARNING, logger="api.services.health"):
        HealthService(repository).check()

    assert caplog.text == ""
