"""Fixtures shared by all tests."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_health_repository
from api.exceptions import DatabaseUnavailableError
from api.main import create_app


class FakeHealthRepository:
    """Stands in for the real data-access layer in unit tests."""

    def __init__(self, *, database_up: bool = True) -> None:
        self.database_up = database_up
        self.ping_calls = 0

    def ping(self) -> None:
        self.ping_calls += 1
        if not self.database_up:
            raise DatabaseUnavailableError from ConnectionError(
                "password authentication failed"
            )


@pytest.fixture
def app() -> Iterator[FastAPI]:
    """A fresh application for every test.

    Overrides are stored on the app object. A new app per test means
    none of them can outlive the test, and clearing at the end is a
    second guard.
    """
    application = create_app()
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """A client that does not run the lifespan, so no engine exists."""
    return TestClient(app)


@pytest.fixture
def fake_health_repository(app: FastAPI) -> FakeHealthRepository:
    """Install a healthy fake. Tests flip database_up as needed."""
    fake = FakeHealthRepository()
    app.dependency_overrides[get_health_repository] = lambda: fake
    return fake
