from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from api.data_access.models.crop import Crop
from api.data_access.models.reference import CropCategory
from api.errors import ApplicationError, ErrorCode
from api.main import app
from api.routers.crops import get_crop_store
from api.services.crops import CropStore


@pytest.fixture
def crop_data():
    return {
        "name": "Test Basil",
        "crop_category_id": 1,
        "description": "Aromatic herb.",
    }


@pytest.fixture
def crop_client(crop_data):
    crop = Crop(
        **crop_data,
        id=1,
        created_at=1000,
        updated_at=1000,
        is_deleted=False,
        crop_category=CropCategory(
            id=1,
            name="Herbs",
            description="Aromatic plants.",
            created_at=1000,
            updated_at=1000,
            is_deleted=False,
        ),
    )

    store = Mock(spec=CropStore)
    store.list_crops.return_value = ([crop], 1)
    store.get_crop.return_value = crop
    store.create_crop.return_value = crop
    store.update_crop.return_value = crop
    store.crop_category_exists.return_value = True
    store.crop_has_harvests.return_value = False

    app.dependency_overrides[get_crop_store] = lambda: store

    try:
        yield TestClient(app), store
    finally:
        app.dependency_overrides.pop(get_crop_store, None)


def test_list_crops(crop_client):
    client, store = crop_client

    response = client.get("/v1/crops?limit=5&offset=0&name=Basil&crop_category_id=1")

    assert response.status_code == 200
    assert response.json()["total"] == 1

    filters = store.list_crops.call_args.kwargs

    assert filters["limit"] == 5
    assert filters["name"] == "Basil"
    assert filters["crop_category_id"] == 1


def test_get_crop(crop_client):
    client, _ = crop_client

    response = client.get("/v1/crops/1")

    assert response.status_code == 200
    assert response.json()["crop_category"]["name"] == "Herbs"


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_missing_crop(crop_client, method):
    client, store = crop_client
    store.get_crop.return_value = None

    kwargs = {"json": {"name": "Updated"}} if method == "patch" else {}

    response = getattr(client, method)("/v1/crops/999", **kwargs)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_create_crop(crop_client, crop_data):
    client, store = crop_client

    response = client.post("/v1/crops", json=crop_data)

    assert response.status_code == 201
    assert response.headers["Location"].endswith("/v1/crops/1")

    store.crop_category_exists.assert_called_once_with(1)
    store.create_crop.assert_called_once()
    store.commit.assert_called_once()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "   "),
        ("name", "A" * 101),
        ("crop_category_id", 0),
        ("description", ""),
        ("is_deleted", True),
    ],
)
def test_invalid_crop_data(crop_client, crop_data, field, value):
    client, store = crop_client
    crop_data[field] = value

    response = client.post("/v1/crops", json=crop_data)

    assert response.status_code == 422
    store.create_crop.assert_not_called()


def test_invalid_category(crop_client, crop_data):
    client, store = crop_client
    store.crop_category_exists.return_value = False

    response = client.post("/v1/crops", json=crop_data)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"
    store.create_crop.assert_not_called()


def test_duplicate_crop(crop_client, crop_data):
    client, store = crop_client

    store.create_crop.side_effect = ApplicationError(
        ErrorCode.DUPLICATE_RESOURCE,
        "Crop name already exists.",
    )

    response = client.post("/v1/crops", json=crop_data)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_RESOURCE"


def test_patch_crop(crop_client):
    client, store = crop_client

    response = client.patch(
        "/v1/crops/1",
        json={"description": "Updated description."},
    )

    assert response.status_code == 200

    patch = store.update_crop.call_args.args[1]

    assert patch == {"description": "Updated description."}

    store.crop_category_exists.assert_not_called()


def test_patch_invalid_category(crop_client):
    client, store = crop_client
    store.crop_category_exists.return_value = False

    response = client.patch(
        "/v1/crops/1",
        json={"crop_category_id": 999},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"
    store.update_crop.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
        {"description": None},
        {"crop_category_id": None},
        {"created_at": 123},
    ],
)
def test_invalid_crop_patch(crop_client, payload):
    client, store = crop_client

    response = client.patch("/v1/crops/1", json=payload)

    assert response.status_code == 422
    store.update_crop.assert_not_called()


def test_crop_with_harvests_cannot_be_deleted(crop_client):
    client, store = crop_client
    store.crop_has_harvests.return_value = True

    response = client.delete("/v1/crops/1")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_IN_USE"

    store.crop_has_harvests.assert_called_once_with(1)
    store.delete_crop.assert_not_called()


def test_delete_crop(crop_client):
    client, store = crop_client

    response = client.delete("/v1/crops/1")

    assert response.status_code == 204
    assert response.content == b""
    store.delete_crop.assert_called_once()
    store.commit.assert_called_once()


def test_crop_store_dependency():
    session = Mock()

    assert get_crop_store(session).session is session


def test_unversioned_crops_route(crop_client):
    client, _ = crop_client

    assert client.get("/crops").status_code == 404
