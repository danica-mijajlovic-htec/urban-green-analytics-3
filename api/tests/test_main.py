"""Tests of the application startup."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.config import get_settings
from api.main import app


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_app_does_not_start_without_api_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("API_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        with TestClient(app):
            pass
