from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.config import get_database_settings, get_settings
from api.data_access.farms import get_farm_repository
from api.data_access.sensors import get_sensor_repository
from api.main import app
from api.tests.fake_farm_store import FakeFarmSensorStore


@pytest.fixture(autouse=True)
def jwt_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv(
        "API_JWT_SECRET_KEY",
        "test-only-signing-key-not-for-production",
    )
    monkeypatch.setenv("API_JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")

    get_settings.cache_clear()
    get_database_settings.cache_clear()

    yield

    get_settings.cache_clear()
    get_database_settings.cache_clear()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture
def farm_store(client: TestClient) -> FakeFarmSensorStore:
    fake = FakeFarmSensorStore()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake
