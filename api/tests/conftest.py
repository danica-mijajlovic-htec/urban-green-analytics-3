import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.config import get_settings
from api.data_access.auth import get_user_auth_repository
from api.data_access.farms import get_farm_repository
from api.data_access.sensors import get_sensor_repository
from api.main import app
from api.security import create_access_token
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.fake_user_auth_store import FakeUserAuthStore

TEST_JWT_SECRET = "test-only-secret-" + "0" * 32
TEST_JWT_EXPIRE_MINUTES = 15


def make_token(user_id: int = 1, *, lifetime: int = 600, now: int | None = None) -> str:
    """A token signed like the API's own, for tests."""
    return create_access_token(
        user_id,
        secret=TEST_JWT_SECRET,
        lifetime_seconds=lifetime,
        now=int(time.time()) if now is None else now,
    )


@pytest.fixture(autouse=True)
def jwt_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("API_JWT_EXPIRE_MINUTES", str(TEST_JWT_EXPIRE_MINUTES))


@pytest.fixture
def anonymous_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """A client that sends no token."""
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture
def client(anonymous_client: TestClient) -> TestClient:
    """The same client, logged in. Most tests use this one."""
    anonymous_client.headers["Authorization"] = f"Bearer {make_token()}"
    return anonymous_client


@pytest.fixture
def auth_store(anonymous_client: TestClient) -> FakeUserAuthStore:
    fake = FakeUserAuthStore()
    fake.add_user()
    app.dependency_overrides[get_user_auth_repository] = lambda: fake
    return fake


@pytest.fixture
def farm_store(anonymous_client: TestClient) -> FakeFarmSensorStore:
    fake = FakeFarmSensorStore()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake
