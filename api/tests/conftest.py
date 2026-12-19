from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles

from api.config import get_database_settings, get_settings
from api.data_access.farms import get_farm_repository
from api.data_access.sensors import get_sensor_repository
from api.data_access.users import get_user_repository
from api.main import app
from api.routers.auth import get_current_user
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.fake_user_store import FakeUserStore

TEST_JWT_SECRET = "test-secret-that-is-long-enough-for-hs256"


@compiles(BigInteger, "sqlite")
def _bigint_as_sqlite_integer(type_, compiler, **kw):
    # SQLite fills in ids only for INTEGER PRIMARY KEY columns, so the
    # BIGINT ids that Postgres generates become INTEGER in the tests.
    return "INTEGER"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    monkeypatch.setenv("API_JWT_SECRET", TEST_JWT_SECRET)
    get_settings.cache_clear()
    get_database_settings.cache_clear()
    # Most tests are about a resource, not about login, so they run as
    # a signed-in user. test_auth_endpoints.py removes this override.
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, email="tester@example.com"
    )
    users = FakeUserStore()
    app.dependency_overrides[get_user_repository] = lambda: users
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    get_database_settings.cache_clear()


@pytest.fixture
def farm_store(client: TestClient) -> FakeFarmSensorStore:
    fake = FakeFarmSensorStore()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake
