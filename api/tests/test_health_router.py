from api.repositories.health import get_health_repository
from api.tests.fakes import BrokenHealthRepository, WorkingHealthRepository


def test_health_returns_200_when_database_is_up(client):
    client.app.dependency_overrides[get_health_repository] = WorkingHealthRepository

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_health_returns_503_when_database_is_down(client):
    client.app.dependency_overrides[get_health_repository] = BrokenHealthRepository

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is not reachable"}
