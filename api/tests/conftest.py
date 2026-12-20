from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger
from sqlalchemy.ext.compiler import compiles

from api.authorization import Permission, Principal
from api.config import get_database_settings, get_settings
from api.data_access.crops import get_crop_repository
from api.data_access.farms import get_farm_repository
from api.data_access.harvests import get_harvest_repository
from api.data_access.reference import get_reference_repository
from api.data_access.sensors import get_sensor_repository
from api.data_access.users import get_user_repository
from api.main import app
from api.routers.auth import get_current_user
from api.routers.authz import get_principal
from api.tests.fake_crop_store import FakeCropStore
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.fake_harvest_store import FakeHarvestStore
from api.tests.fake_user_store import PASSWORD, FakeUserStore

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
    # Most tests are about a resource, not about login or roles, so
    # they run as a signed-in admin. The as_user fixture and
    # test_auth_endpoints.py remove both overrides to check the real
    # token and permission checks.
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, email="tester@example.com"
    )
    app.dependency_overrides[get_principal] = lambda: Principal(
        1, (Permission("admin", None),)
    )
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


@pytest.fixture
def harvest_store(client: TestClient) -> FakeHarvestStore:
    fake = FakeHarvestStore()
    app.dependency_overrides[get_harvest_repository] = lambda: fake
    return fake


@pytest.fixture
def crop_store(client: TestClient) -> FakeCropStore:
    fake = FakeCropStore()
    fake.add_crop(
        {
            "name": "Basil",
            "crop_category_id": 1,
            "description": "Crop.",
            "created_at": 1,
            "updated_at": 1,
        }
    )
    app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


class EmptyReferenceStore:
    """Reference lists are not under test, only who may read them."""

    def list_reference(self, kind, *, limit, offset):
        return [], 0


@pytest.fixture
def reference_store(client: TestClient) -> EmptyReferenceStore:
    fake = EmptyReferenceStore()
    app.dependency_overrides[get_reference_repository] = lambda: fake
    return fake


@pytest.fixture
def as_user(client: TestClient):
    """Sign in through the real login and send the token from then on.

    The test client has stand-ins for the signed-in user and their
    permissions. This removes both, so the real token check, the real
    permission lookup and the real matrix decide each request.

    `as_user.users` is the fake user store, so a test can change a
    user's permissions after signing in.
    """
    fake_users = FakeUserStore()
    app.dependency_overrides[get_user_repository] = lambda: fake_users
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_principal, None)

    def sign_in(email: str) -> TestClient:
        response = client.post(
            "/v1/auth/login", data={"username": email, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        return client

    sign_in.users = fake_users
    return sign_in
