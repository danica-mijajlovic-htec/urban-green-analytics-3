from fastapi.testclient import TestClient

from api.tests.conftest import FakeHealthRepository


def test_health_returns_200_when_database_is_reachable(
    client: TestClient, fake_health_repository: FakeHealthRepository
):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_health_returns_503_when_database_is_unreachable(
    client: TestClient, fake_health_repository: FakeHealthRepository
):
    fake_health_repository.database_up = False

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "down"}


def test_overrides_do_not_leak_between_tests(client: TestClient):
    # The fake fixture is not used here, so the app has no override.
    assert client.app.dependency_overrides == {}
