from fastapi.testclient import TestClient

from api.data_access.health import get_health_repository
from api.main import app


class FakeHealthRepository:
    def __init__(self, reachable: bool):
        self.reachable = reachable

    def is_database_reachable(self):
        return self.reachable


def test_health_returns_200_when_database_is_reachable(client: TestClient):
    app.dependency_overrides[get_health_repository] = lambda: FakeHealthRepository(
        reachable=True
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "reachable"}


def test_health_returns_503_when_database_is_unreachable(client: TestClient):
    app.dependency_overrides[get_health_repository] = lambda: FakeHealthRepository(
        reachable=False
    )

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unreachable"}
