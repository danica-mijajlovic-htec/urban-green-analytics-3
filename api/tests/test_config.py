import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import (
    DatabaseSettings,
    Settings,
    get_database_settings,
    get_settings,
)
from api.db import get_engine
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


def test_settings_read_jwt_configuration(monkeypatch):
    monkeypatch.setenv("API_JWT_SECRET_KEY", "a" * 64)
    monkeypatch.setenv("API_JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "15")

    settings = Settings(database_url="postgresql+psycopg://db/test")

    assert settings.jwt_secret_key.get_secret_value() == "a" * 64
    assert settings.jwt_access_token_expire_minutes == 15


def test_settings_require_jwt_secret_key(monkeypatch):
    monkeypatch.delenv("API_JWT_SECRET_KEY", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(database_url="postgresql+psycopg://db/test")

    assert any(
        error["loc"] == ("jwt_secret_key",)
        for error in exc_info.value.errors(include_input=False)
    )


@pytest.mark.parametrize("secret", ["", "short-secret", " " * 64])
def test_settings_reject_invalid_jwt_secret_key(monkeypatch, secret):
    monkeypatch.setenv("API_JWT_SECRET_KEY", secret)

    with pytest.raises(ValidationError) as exc_info:
        Settings(database_url="postgresql+psycopg://db/test")

    assert any(
        error["loc"] == ("jwt_secret_key",)
        for error in exc_info.value.errors(include_input=False)
    )


@pytest.mark.parametrize("lifetime", ["0", "-1", "invalid"])
def test_settings_reject_invalid_token_lifetime(monkeypatch, lifetime):
    monkeypatch.setenv(
        "API_JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
        lifetime,
    )

    with pytest.raises(ValidationError) as exc_info:
        Settings(database_url="postgresql+psycopg://db/test")

    assert any(
        error["loc"] == ("jwt_access_token_expire_minutes",)
        for error in exc_info.value.errors(include_input=False)
    )


def test_settings_default_token_lifetime(monkeypatch):
    monkeypatch.delenv(
        "API_JWT_ACCESS_TOKEN_EXPIRE_MINUTES",
        raising=False,
    )

    settings = Settings(database_url="postgresql+psycopg://db/test")

    assert settings.jwt_access_token_expire_minutes == 30


def test_settings_mask_jwt_secret_key(monkeypatch):
    secret = "test-secret-" * 5
    monkeypatch.setenv("API_JWT_SECRET_KEY", secret)

    settings = Settings(database_url="postgresql+psycopg://db/test")

    assert secret not in repr(settings)
    assert secret not in str(settings)


def test_settings_hide_secret_in_validation_error(monkeypatch):
    secret = "invalid-secret"
    monkeypatch.setenv("API_JWT_SECRET_KEY", secret)

    with pytest.raises(ValidationError) as exc_info:
        Settings(database_url="postgresql+psycopg://db/test")

    assert secret not in str(exc_info.value)


def test_app_does_not_start_without_jwt_secret_key(monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL",
        "postgresql+psycopg://db/test",
    )
    monkeypatch.delenv("API_JWT_SECRET_KEY", raising=False)

    get_settings.cache_clear()

    with pytest.raises(ValidationError) as exc_info:
        with TestClient(app):
            pass

    assert any(
        error["loc"] == ("jwt_secret_key",)
        for error in exc_info.value.errors(include_input=False)
    )


def test_database_settings_do_not_require_jwt_secret(monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )
    monkeypatch.delenv("API_JWT_SECRET_KEY", raising=False)

    settings = DatabaseSettings()

    assert settings.database_url == ("postgresql+psycopg://test:test@localhost/test")
    assert not hasattr(settings, "jwt_secret_key")
    assert not hasattr(settings, "jwt_access_token_expire_minutes")


def test_database_settings_require_database_url(monkeypatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        DatabaseSettings()

    assert any(
        error["loc"] == ("database_url",)
        for error in exc_info.value.errors(include_input=False)
    )


def test_get_database_settings_without_jwt_secret(monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )
    monkeypatch.delenv("API_JWT_SECRET_KEY", raising=False)

    settings = get_database_settings()

    assert isinstance(settings, DatabaseSettings)
    assert settings is get_database_settings()


def test_create_database_engine_without_jwt_secret(monkeypatch):
    monkeypatch.setenv(
        "API_DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )
    monkeypatch.delenv("API_JWT_SECRET_KEY", raising=False)

    get_engine.cache_clear()
    get_database_settings.cache_clear()

    engine = get_engine()

    try:
        assert engine.url.database == "test"
        assert engine.url.drivername == "postgresql+psycopg"
    finally:
        engine.dispose()
        get_engine.cache_clear()
        get_database_settings.cache_clear()
