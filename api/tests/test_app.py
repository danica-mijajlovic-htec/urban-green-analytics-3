"""Tests of the wiring: lifespan, session handling and the docs.

They use an in-memory SQLite database, so no server is needed. They
prove the pieces are connected, not that any Postgres query works.
"""

from fastapi.testclient import TestClient

from api.main import create_app


def test_docs_page_loads(client: TestClient):
    assert client.get("/docs").status_code == 200


def test_lifespan_builds_a_working_session_factory(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "sqlite://")

    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_health_is_503_when_the_real_connection_fails(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "sqlite:////no/such/dir/x.db")

    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "down"}
