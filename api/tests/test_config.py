import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import get_settings
from api.main import app


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_database_url_is_read_from_api_prefixed_variable(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")

    assert get_settings().database_url == "postgresql+psycopg://u:p@db:5432/x"


def test_app_does_not_start_without_database_url(monkeypatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass


def test_app_starts_when_database_url_is_set(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")

    with TestClient(app):
        pass
