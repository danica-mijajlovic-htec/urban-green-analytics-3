import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import DatabaseSettings, Settings, get_database_settings, get_settings
from api.main import app

DATABASE_URL = "postgresql+psycopg://user:secret@db:5432/urban"
JWT_SECRET = "a-secret-that-is-long-enough-for-hs256"


def test_settings_read_database_url_from_api_database_url(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    get_settings.cache_clear()

    assert get_settings().database_url == DATABASE_URL
    get_settings.cache_clear()


def test_settings_ignore_variables_without_api_prefix(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)

    with pytest.raises(ValidationError):
        Settings()


def test_app_does_not_start_without_database_url(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass

    get_settings.cache_clear()


def test_app_does_not_start_without_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET", raising=False)
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass

    get_settings.cache_clear()


def test_short_jwt_secret_is_rejected(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", "change-me")

    with pytest.raises(ValidationError):
        Settings()


def test_token_lifetime_defaults_to_15_minutes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    monkeypatch.delenv("API_ACCESS_TOKEN_MINUTES", raising=False)

    assert Settings().access_token_minutes == 15


def test_jwt_secret_is_hidden_when_settings_are_printed(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)

    settings = Settings()

    assert JWT_SECRET not in repr(settings)
    assert settings.jwt_secret.get_secret_value() == JWT_SECRET


def test_database_settings_need_no_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET", raising=False)
    get_database_settings.cache_clear()

    assert DatabaseSettings().database_url == DATABASE_URL
    assert get_database_settings().database_url == DATABASE_URL
    get_database_settings.cache_clear()
