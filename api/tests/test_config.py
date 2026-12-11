import pytest
from app.config import Settings, get_settings
from pydantic import ValidationError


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
