"""Fixtures shared by all API tests."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.config import get_settings
from api.main import app

TEST_DATABASE_URL = "postgresql+psycopg://test:test@localhost:5432/test"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Test client with test settings; cleans up after each test."""
    monkeypatch.setenv("API_DATABASE_URL", TEST_DATABASE_URL)
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
