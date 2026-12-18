from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import (
    DatabaseSettings,
    SeedSettings,
    Settings,
    get_database_settings,
    get_seed_settings,
    get_settings,
)
from api.main import app
from api.tests.conftest import TEST_JWT_EXPIRE_MINUTES, TEST_JWT_SECRET

DATABASE_URL = "postgresql+psycopg://user:secret@db:5432/urban"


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


def test_settings_read_the_token_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)

    settings = Settings()

    assert settings.jwt_secret.get_secret_value() == TEST_JWT_SECRET
    assert settings.jwt_expire_minutes == TEST_JWT_EXPIRE_MINUTES


@pytest.mark.parametrize(
    ("variable", "field"),
    [
        ("API_JWT_SECRET", "jwt_secret"),
        ("API_JWT_EXPIRE_MINUTES", "jwt_expire_minutes"),
    ],
)
def test_app_does_not_start_without_token_settings(
    monkeypatch: pytest.MonkeyPatch, variable: str, field: str
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv(variable)
    get_settings.cache_clear()

    with pytest.raises(ValidationError, match=field):
        with TestClient(app):
            pass

    get_settings.cache_clear()


@pytest.mark.parametrize("secret", ["", "short", "x" * 31])
def test_settings_reject_a_short_jwt_secret(
    monkeypatch: pytest.MonkeyPatch, secret: str
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", secret)

    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings()


@pytest.mark.parametrize("minutes", ["0", "-5", "1441", "abc", ""])
def test_settings_reject_an_invalid_token_lifetime(
    monkeypatch: pytest.MonkeyPatch, minutes: str
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_EXPIRE_MINUTES", minutes)

    with pytest.raises(ValidationError, match="jwt_expire_minutes"):
        Settings()


def test_settings_never_show_the_jwt_secret(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)

    settings = Settings()

    assert TEST_JWT_SECRET not in repr(settings)
    assert TEST_JWT_SECRET not in str(settings)


def test_a_rejected_jwt_secret_is_not_in_the_error(
    monkeypatch: pytest.MonkeyPatch,
):
    too_short = "do-not-leak-me"
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_JWT_SECRET", too_short)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert too_short not in str(error.value)


def test_seeding_is_off_by_default(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_SEED_USERS", raising=False)
    monkeypatch.delenv("API_USERS_CSV_PATH", raising=False)

    settings = SeedSettings()

    assert settings.seed_users is False
    assert settings.users_csv_path == Path("/data/users_export.csv")


def test_seed_settings_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_SEED_USERS", "true")
    monkeypatch.setenv("API_USERS_CSV_PATH", "/tmp/users.csv")

    settings = SeedSettings()

    assert settings.seed_users is True
    assert settings.users_csv_path == Path("/tmp/users.csv")


def test_the_seed_step_needs_no_token_settings(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET")
    monkeypatch.delenv("API_JWT_EXPIRE_MINUTES")
    get_seed_settings.cache_clear()

    assert get_seed_settings().database_url == DATABASE_URL
    get_seed_settings.cache_clear()


def test_the_database_connection_needs_no_token_settings(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_JWT_SECRET")
    monkeypatch.delenv("API_JWT_EXPIRE_MINUTES")
    get_database_settings.cache_clear()

    assert get_database_settings().database_url == DATABASE_URL
    get_database_settings.cache_clear()


def test_the_api_has_no_seed_settings():
    assert not set(Settings.model_fields) & {"seed_users", "users_csv_path"}
    assert set(DatabaseSettings.model_fields) == {"database_url"}
