import pytest

from api import database
from api.database import CONNECT_TIMEOUT_SECONDS, create_db_engine
from api.settings import Settings


@pytest.fixture
def captured_kwargs(monkeypatch) -> dict:
    """Capture the arguments of create_engine without connecting."""
    captured: dict = {}

    def fake_create_engine(url, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(database, "create_engine", fake_create_engine)
    return captured


def test_postgres_connections_get_a_short_timeout(monkeypatch, captured_kwargs):
    monkeypatch.setenv("API_DATABASE_URL", "postgresql+psycopg://u:p@h/db")

    create_db_engine(Settings(_env_file=None))

    assert captured_kwargs["connect_args"] == {
        "connect_timeout": CONNECT_TIMEOUT_SECONDS
    }


def test_other_drivers_do_not_get_the_postgres_option(monkeypatch, captured_kwargs):
    monkeypatch.setenv("API_DATABASE_URL", "sqlite://")

    create_db_engine(Settings(_env_file=None))

    assert captured_kwargs["connect_args"] == {}
