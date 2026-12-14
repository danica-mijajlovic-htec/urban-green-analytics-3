import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import Settings, get_settings
from api.main import app


def test_settings_read_database_url_from_api_database_url(monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://user:secret@db:5432/urban"
    )
    get_settings.cache_clear()

    assert (
        get_settings().database_url == "postgresql+psycopg://user:secret@db:5432/urban"
    )
    get_settings.cache_clear()


def test_settings_ignore_variables_without_api_prefix(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:secret@db:5432/urban")

    with pytest.raises(ValidationError):
        Settings()


def test_app_does_not_start_without_database_url(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass

    get_settings.cache_clear()
