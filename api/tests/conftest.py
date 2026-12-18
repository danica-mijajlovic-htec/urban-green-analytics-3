from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.config import get_database_settings, get_settings
from api.data_access.auth import get_auth_repository
from api.data_access.farms import get_farm_repository
from api.data_access.sensors import get_sensor_repository
from api.main import app
from api.models import User
from api.security import DUMMY_HASH, create_access_token
from api.tests.fake_farm_store import FakeFarmSensorStore


class FakeAuthRepository:
    def __init__(self, user: User):
        self.user = user

    def get_by_id(self, user_id: int) -> User | None:
        if self.user.id == user_id and not self.user.is_deleted:
            return self.user
        return None

    def get_by_email(self, email: str) -> User | None:
        if self.user.email == email and not self.user.is_deleted:
            return self.user
        return None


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
def auth_repository() -> FakeAuthRepository:
    return FakeAuthRepository(
        User(
            id=1,
            email="test@example.com",
            full_name="Test User",
            password_hash=DUMMY_HASH,
            created_at=1000,
            updated_at=1000,
            is_deleted=False,
        )
    )


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    auth_repository: FakeAuthRepository,
) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    get_settings.cache_clear()

    app.dependency_overrides[get_auth_repository] = lambda: auth_repository

    try:
        with TestClient(app) as test_client:
            token = create_access_token(
                auth_repository.user.id,
                get_settings(),
            )

            test_client.headers["Authorization"] = f"Bearer {token}"

            yield test_client
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


@pytest.fixture
def farm_store(client: TestClient) -> FakeFarmSensorStore:
    fake = FakeFarmSensorStore()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    app.dependency_overrides[get_sensor_repository] = lambda: fake
    return fake
