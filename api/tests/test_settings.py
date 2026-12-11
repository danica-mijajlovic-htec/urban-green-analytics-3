import pytest
from pydantic import ValidationError

from api.settings import Settings


def test_reads_database_url_from_prefixed_variable(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@h/db")

    settings = Settings(_env_file=None)

    assert settings.database_url.get_secret_value() == ("postgresql+psycopg://u:p@h/db")


def test_fails_when_database_url_is_missing(monkeypatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_ignores_variables_without_the_api_prefix(monkeypatch):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_ignores_unrelated_variables_in_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("API_DATABASE_URL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "API_DATABASE_URL=postgresql+psycopg://u:p@h/db\nPOSTGRES_USER=x\n"
    )

    settings = Settings(_env_file=env_file)

    assert settings.database_url.get_secret_value().endswith("@h/db")


def test_password_is_not_shown_in_repr(monkeypatch):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:secret@h/db")

    assert "secret" not in repr(Settings(_env_file=None))
