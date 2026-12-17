from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.config import get_settings
from api.data_access.farms import get_farm_repository
from api.data_access.sensors import get_sensor_repository
from api.main import app
from api.routers.security import get_current_user
from api.schemas.auth import CurrentUser
from api.tests.fake_farm_store import FakeFarmSensorStore

JWT_SECRET = "test-secret-" + "x" * 32


@pytest.fixture
def anonymous_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture
def client(anonymous_client: TestClient) -> TestClient:
    # Logged-in client: token check replaced for simple endpoint tests.
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=1)
    return anonymous_client


@pytest.fixture
def farm_store(client: TestClient) -> FakeFarmSensorStore:
    fake = FakeFarmSensorStore()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake
