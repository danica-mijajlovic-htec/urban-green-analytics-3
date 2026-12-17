import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import Settings, get_database_settings, get_settings
from api.db import get_engine
from api.main import app

DATABASE_URL = "postgresql+psycopg://user:secret@db:5432/urban"
JWT_SECRET = "x" * 32


@pytest.fixture(autouse=True)
def fresh_settings():
    get_settings.cache_clear()
    get_database_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_database_settings.cache_clear()
    get_engine.cache_clear()


def test_settings_read_database_url_from_api_database_url(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)

    assert get_settings().database_url == DATABASE_URL


def test_settings_ignore_variables_without_api_prefix(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)

    with pytest.raises(ValidationError):
        Settings()


def test_jwt_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("API_JWT_EXPIRE_MINUTES", "5")

    settings = Settings()

    assert settings.jwt_secret.get_secret_value() == JWT_SECRET
    assert settings.jwt_expire_minutes == 5


def test_token_lifetime_defaults_to_30_minutes(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    monkeypatch.delenv("API_JWT_EXPIRE_MINUTES", raising=False)

    assert Settings().jwt_expire_minutes == 30


def test_token_lifetime_must_be_positive(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("API_JWT_EXPIRE_MINUTES", "0")

    with pytest.raises(ValidationError):
        Settings()


def test_a_short_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", "too-short")

    with pytest.raises(ValidationError):
        Settings()


def test_the_secret_is_not_shown_when_settings_are_printed(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", "visible-" + JWT_SECRET)

    assert "visible-" not in repr(Settings())


def test_app_does_not_start_without_database_url(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("API_JWT_SECRET", JWT_SECRET)

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass


def test_app_does_not_start_without_a_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET", raising=False)

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass


def test_the_engine_is_built_without_the_jwt_secret(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET", raising=False)

    engine = get_engine()

    assert engine.url.host == "db"
    engine.dispose()
