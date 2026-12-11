import logging

from api.services.health import HealthService
from api.tests.conftest import FakeHealthRepository


def test_reports_database_up_when_ping_succeeds():
    repository = FakeHealthRepository(database_up=True)

    report = HealthService(repository).check()

    assert report.database_up is True


def test_reports_database_down_when_ping_fails():
    repository = FakeHealthRepository(database_up=False)

    report = HealthService(repository).check()

    assert report.database_up is False


def test_asks_the_database_exactly_once_per_check():
    repository = FakeHealthRepository()

    HealthService(repository).check()

    assert repository.ping_calls == 1


def test_logs_the_cause_when_the_database_is_down(caplog):
    repository = FakeHealthRepository(database_up=False)

    with caplog.at_level(logging.ERROR):
        HealthService(repository).check()

    assert "Database health check failed" in caplog.text
    assert "password authentication failed" in caplog.text


def test_logs_nothing_when_the_database_is_up(caplog):
    repository = FakeHealthRepository(database_up=True)

    with caplog.at_level(logging.DEBUG):
        HealthService(repository).check()

    assert caplog.records == []
