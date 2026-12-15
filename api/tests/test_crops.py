from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.crop import get_crop_repository
from api.errors import ConflictError
from api.main import app

CATEGORY_IDS = {"Leafy Greens": 1, "Herbs": 2}
CATEGORY_NAMES = {1: "Leafy Greens", 2: "Herbs"}


def make_crop(crop_id: int, name: str, category_id: int, description: str):
    return SimpleNamespace(
        id=crop_id,
        name=name,
        crop_category_id=category_id,
        category=SimpleNamespace(name=CATEGORY_NAMES[category_id]),
        description=description,
        created_at=1000,
        updated_at=1000,
    )


class FakeCropRepository:
    def __init__(self) -> None:
        self.crops = {
            1: make_crop(1, "Arugula", 1, "Peppery salad green"),
            2: make_crop(2, "Chives", 2, "Mild onion herb"),
        }
        self.list_calls: list[tuple[int, int, int | None]] = []

    def list_crops(self, limit: int, offset: int, category_id: int | None):
        self.list_calls.append((limit, offset, category_id))
        rows = [
            crop
            for crop in self.crops.values()
            if category_id is None or crop.crop_category_id == category_id
        ]
        return rows[offset : offset + limit], len(rows)

    def get_crop(self, crop_id: int):
        return self.crops.get(crop_id)

    def find_category_id(self, name: str):
        return CATEGORY_IDS.get(name)

    def _check_name(self, name: str, crop_id: int | None = None) -> None:
        for crop in self.crops.values():
            if crop.name == name and crop.id != crop_id:
                raise ConflictError("A crop with this name already exists.")

    def add_crop(self, name: str, category_id: int, description: str):
        self._check_name(name)
        crop = make_crop(max(self.crops) + 1, name, category_id, description)
        self.crops[crop.id] = crop
        return crop

    def update_crop(self, crop, changes):
        if "name" in changes:
            self._check_name(changes["name"], crop.id)
        for column, value in changes.items():
            setattr(crop, column, value)
        crop.category = SimpleNamespace(name=CATEGORY_NAMES[crop.crop_category_id])
        crop.updated_at = 2000
        return crop

    def delete_crop(self, crop) -> None:
        del self.crops[crop.id]


@pytest.fixture
def repository(client: TestClient) -> FakeCropRepository:
    fake = FakeCropRepository()
    app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


ARUGULA = {
    "id": 1,
    "name": "Arugula",
    "category": "Leafy Greens",
    "description": "Peppery salad green",
    "created_at": 1000,
    "updated_at": 1000,
}


# GET /crops


def test_list_returns_a_page_of_crops(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.get("/v1/crops?limit=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [ARUGULA],
        "total": 2,
        "limit": 1,
        "offset": 0,
    }


def test_list_filters_by_category(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.get("/v1/crops?category=Herbs")

    assert response.status_code == 200
    assert [crop["name"] for crop in response.json()["items"]] == ["Chives"]
    assert repository.list_calls == [(20, 0, 2)]


def test_list_rejects_unknown_category(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.get("/v1/crops?category=Herb")

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


# GET /crops/{id}


def test_get_returns_the_crop(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.get("/v1/crops/1")

    assert response.status_code == 200
    assert response.json() == ARUGULA


def test_get_missing_crop_is_404(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.get("/v1/crops/99")

    assert response.status_code == 404
    assert response.json()["detail"] == "Crop 99 does not exist."


# POST /crops


def test_create_returns_the_new_crop(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.post(
        "/v1/crops",
        json={"name": "Basil", "category": "Herbs", "description": "Sweet herb"},
    )

    assert response.status_code == 201
    assert response.json() == {
        "id": 3,
        "name": "Basil",
        "category": "Herbs",
        "description": "Sweet herb",
        "created_at": 1000,
        "updated_at": 1000,
    }
    assert repository.crops[3].crop_category_id == 2


def test_create_with_taken_name_is_409(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.post(
        "/v1/crops",
        json={"name": "Arugula", "category": "Herbs", "description": "Again"},
    )

    assert response.status_code == 409


def test_create_with_unknown_category_is_422(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.post(
        "/v1/crops",
        json={"name": "Basil", "category": "Herb", "description": "Typo"},
    )

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


@pytest.mark.parametrize(
    "body",
    [
        {"category": "Herbs", "description": "No name"},
        {"name": "   ", "category": "Herbs", "description": "Blank name"},
        {"name": "x" * 101, "category": "Herbs", "description": "Too long"},
        {"name": "Basil", "category": "Herbs", "description": "x", "color": "green"},
    ],
)
def test_create_rejects_invalid_body(
    client: TestClient, repository: FakeCropRepository, body: dict[str, str]
) -> None:
    response = client.post("/v1/crops", json=body)

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"
    assert 3 not in repository.crops


# PATCH /crops/{id}


def test_update_changes_only_the_sent_fields(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/1", json={"description": "Spicy"})

    assert response.status_code == 200
    assert response.json() == {
        **ARUGULA,
        "description": "Spicy",
        "updated_at": 2000,
    }


def test_update_can_change_the_category(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/1", json={"category": "Herbs"})

    assert response.status_code == 200
    assert response.json()["category"] == "Herbs"
    assert repository.crops[1].crop_category_id == 2


def test_update_missing_crop_is_404(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/99", json={"description": "Spicy"})

    assert response.status_code == 404


def test_update_to_taken_name_is_409(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/1", json={"name": "Chives"})

    assert response.status_code == 409


def test_update_with_unknown_category_is_422(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/1", json={"category": "Herb"})

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


def test_update_rejects_null(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.patch("/v1/crops/1", json={"name": None})

    assert response.status_code == 422
    assert repository.crops[1].name == "Arugula"


# DELETE /crops/{id}


def test_delete_removes_the_crop(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.delete("/v1/crops/1")

    assert response.status_code == 204
    assert client.get("/v1/crops/1").status_code == 404


def test_delete_missing_crop_is_404(
    client: TestClient, repository: FakeCropRepository
) -> None:
    response = client.delete("/v1/crops/99")

    assert response.status_code == 404
