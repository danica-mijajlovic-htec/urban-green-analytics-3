from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.config import get_settings
from api.main import app
from api.models import (
    Base,
    City,
    CropCategory,
    GrowingSystemType,
    InfrastructureType,
    SensorType,
)
from api.services import clock

STAMPS = {"created_at": 1, "updated_at": 1}


@pytest.fixture
def session() -> Iterator[Session]:
    # In-memory SQLite with the reference data repositories need.
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    City(
                        id=1,
                        name="Berlin",
                        region="Berlin",
                        country="Germany",
                        **STAMPS,
                    ),
                    CropCategory(id=1, name="Herbs", description="x", **STAMPS),
                    CropCategory(id=2, name="Leafy Greens", description="x", **STAMPS),
                    InfrastructureType(
                        id=1, name="Aeroponic", description="x", **STAMPS
                    ),
                    GrowingSystemType(id=1, name="Vertical", description="x", **STAMPS),
                    SensorType(
                        id=1,
                        name="Temperature",
                        description="x",
                        unit="°C",
                        normal_min=18,
                        normal_max=25,
                        **STAMPS,
                    ),
                    SensorType(
                        id=2,
                        name="Humidity",
                        description="x",
                        unit="%",
                        normal_min=50,
                        normal_max=70,
                        **STAMPS,
                    ),
                ]
            )

            session.commit()
            yield session
    finally:
        engine.dispose()


@pytest.fixture
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: 1000)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv(
        "API_DATABASE_URL", "postgresql+psycopg://test:test@localhost/test"
    )
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
