import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture
def client():
    yield TestClient(app)
    # Clear shared app overrides after each test.
    app.dependency_overrides.clear()
