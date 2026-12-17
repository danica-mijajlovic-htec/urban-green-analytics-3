import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import SeedSettings, Settings, get_settings
from api.main import app

TEST_SECRET = "test-secret-that-is-long-enough-32"


def test_settings_read_database_url_from_api_database_url(monkeypatch):
    monkeypatch.setenv("API_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://user:secret@db:5432/urban"
    )
    get_settings.cache_clear()

    assert (
        get_settings().database_url == "postgresql+psycopg://user:secret@db:5432/urban"
    )
    get_settings.cache_clear()


def test_settings_ignore_variables_without_api_prefix(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_JWT_SECRET", TEST_SECRET)
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:secret@db:5432/urban")

    with pytest.raises(ValidationError):
        Settings()


def test_app_does_not_start_without_database_url(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("API_JWT_SECRET", TEST_SECRET)
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    get_settings.cache_clear()

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass

    get_settings.cache_clear()


def set_required_env(monkeypatch, secret=TEST_SECRET):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@db/urban")
    monkeypatch.setenv("API_JWT_SECRET", secret)
    get_settings.cache_clear()


def test_token_lifetime_defaults_to_15_minutes(monkeypatch):
    set_required_env(monkeypatch)
    monkeypatch.delenv("API_JWT_EXPIRE_MINUTES", raising=False)

    assert get_settings().jwt_expire_minutes == 15


def test_settings_read_the_signing_secret_and_token_lifetime(monkeypatch):
    set_required_env(monkeypatch)
    monkeypatch.setenv("API_JWT_EXPIRE_MINUTES", "5")

    settings = get_settings()

    assert settings.jwt_secret.get_secret_value() == TEST_SECRET
    assert settings.jwt_expire_minutes == 5


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("API_JWT_SECRET", "too-short"),
        ("API_JWT_EXPIRE_MINUTES", "0"),
        ("API_JWT_EXPIRE_MINUTES", "61"),
    ],
)
def test_settings_reject_unsafe_token_settings(monkeypatch, name, value):
    set_required_env(monkeypatch)
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        get_settings()


def test_the_signing_secret_never_shows_when_settings_are_printed(monkeypatch):
    set_required_env(monkeypatch)

    assert TEST_SECRET not in repr(get_settings())
    assert TEST_SECRET not in str(get_settings().jwt_secret)


def test_seed_settings_need_no_signing_secret(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@db/urban")
    monkeypatch.delenv("API_JWT_SECRET", raising=False)

    settings = SeedSettings()

    assert settings.users_csv == "data/users_export.csv"
    assert not hasattr(settings, "jwt_secret")
