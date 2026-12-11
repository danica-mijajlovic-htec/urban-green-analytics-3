"""Tests of the settings read from the environment."""

from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from api.config import Settings, get_settings

URL = "postgresql+psycopg://user:password@localhost:5432/db"


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    """Clear the get_settings cache around every test."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_database_url_is_read_from_api_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATABASE_URL", URL)

    assert Settings().database_url == URL


def test_settings_fail_without_api_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("API_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings()


def test_get_settings_reads_the_environment_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATABASE_URL", URL)
    first = get_settings()
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://other")

    assert get_settings() is first


def test_settings_fail_with_empty_api_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_DATABASE_URL", "")

    with pytest.raises(ValidationError):
        Settings()
