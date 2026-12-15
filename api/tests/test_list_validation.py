from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.routers.crops import get_crop_store
from api.routers.farms import get_farm_store
from api.routers.reference import get_reference_store
from api.routers.sensors import get_sensor_store


@pytest.fixture
def validation_client():
    store = Mock()

    dependencies = [
        get_crop_store,
        get_farm_store,
        get_reference_store,
        get_sensor_store,
    ]

    for dependency in dependencies:
        app.dependency_overrides[dependency] = lambda: store

    try:
        yield TestClient(app), store
    finally:
        for dependency in dependencies:
            app.dependency_overrides.pop(dependency, None)


@pytest.mark.parametrize(
    "endpoint",
    [
        "farms",
        "sensors",
        "crops",
        "cities",
        "infrastructure-types",
        "growing-system-types",
        "sensor-types",
        "crop-categories",
    ],
)
@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=101", "offset=-1"],
)
def test_invalid_pagination(validation_client, endpoint, query):
    client, store = validation_client

    response = client.get(f"/v1/{endpoint}?{query}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    assert store.mock_calls == []
