import pytest
from fastapi.testclient import TestClient

from api.data_access.crops import get_crop_repository
from api.main import app
from api.models import Crop, CropCategory

HERBS = CropCategory(id=1, name="Herbs", description="-")
GREENS = CropCategory(id=2, name="Leafy greens", description="-")

NEW_CROP = {
    "name": "Mint",
    "crop_category_id": 1,
    "description": "Fresh mint.",
}


def make_crop(crop_id: int, name: str, category: CropCategory = HERBS) -> Crop:
    return Crop(
        id=crop_id,
        name=name,
        crop_category_id=category.id,
        description="-",
        created_at=1797249600,
        updated_at=1797249600,
        is_deleted=False,
        crop_category=category,
    )


class FakeCropStore:
    def __init__(self):
        self.crops: dict[int, Crop] = {}
        self.categories = {HERBS.id: HERBS, GREENS.id: GREENS}
        self.commits = 0

    def put(self, crop: Crop) -> None:
        self.crops[crop.id] = crop

    def list(self, filters, page):
        crops = [c for c in self.crops.values() if not c.is_deleted]
        if filters.name:
            crops = [c for c in crops if filters.name.lower() in c.name.lower()]
        if filters.crop_category_id is not None:
            crops = [c for c in crops if c.crop_category_id == filters.crop_category_id]
        return crops[page.offset : page.offset + page.limit], len(crops)

    def get(self, crop_id):
        crop = self.crops.get(crop_id)
        return crop if crop is not None and not crop.is_deleted else None

    def name_taken(self, name, exclude_id=None):
        return any(c.name == name and c.id != exclude_id for c in self.crops.values())

    def reference_exists(self, kind, ref_id):
        return kind == "crop_category" and ref_id in self.categories

    def create(self, values):
        crop = Crop(**values)
        crop.id = max(self.crops, default=0) + 1
        crop.is_deleted = False
        crop.created_at = crop.updated_at = 1797249600
        self.put(crop)
        return crop.id

    def update(self, crop_id, changes):
        for field, value in changes.items():
            setattr(self.crops[crop_id], field, value)

    def mark_deleted(self, crop_id):
        self.crops[crop_id].is_deleted = True

    def commit(self):
        for crop in self.crops.values():
            crop.crop_category = self.categories[crop.crop_category_id]
        self.commits += 1


@pytest.fixture
def store(client: TestClient) -> FakeCropStore:
    fake = FakeCropStore()
    fake.put(make_crop(1, "Basil"))
    fake.put(make_crop(2, "Lettuce", category=GREENS))
    app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


# ---------- List ----------


def test_list_crops_returns_a_page(client, store):
    body = client.get("/v1/crops").json()

    assert [crop["id"] for crop in body["items"]] == [1, 2]
    assert body["total"] == 2


def test_list_crops_filters_by_category(client, store):
    body = client.get("/v1/crops?crop_category_id=2").json()

    assert [crop["id"] for crop in body["items"]] == [2]


def test_list_crops_filters_by_part_of_the_name(client, store):
    body = client.get("/v1/crops?name=bas").json()

    assert [crop["id"] for crop in body["items"]] == [1]


# ---------- Get ----------


def test_get_crop_returns_the_api_shape(client, store):
    response = client.get("/v1/crops/1")

    assert response.status_code == 200
    crop = response.json()
    assert crop["name"] == "Basil"
    assert crop["crop_category"] == {"id": 1, "name": "Herbs"}
    assert "crop_category_id" not in crop
    assert "is_deleted" not in crop


def test_get_missing_crop_returns_404(client, store):
    response = client.get("/v1/crops/999")

    assert response.status_code == 404


# ---------- Create ----------


def test_create_crop_returns_201_and_the_new_crop(client, store):
    response = client.post("/v1/crops", json=NEW_CROP)

    assert response.status_code == 201
    assert response.json()["name"] == "Mint"
    assert store.commits == 1


def test_create_crop_with_a_taken_name_returns_409(client, store):
    response = client.post("/v1/crops", json={**NEW_CROP, "name": "Basil"})

    assert response.status_code == 409
    assert store.commits == 0


def test_create_crop_with_a_missing_category_returns_422(client, store):
    response = client.post("/v1/crops", json={**NEW_CROP, "crop_category_id": 999})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_reference"
    assert error["details"][0]["field"] == "crop_category_id"
    assert store.commits == 0


@pytest.mark.parametrize(
    "change",
    [{"name": ""}, {"description": ""}, {"crop_category_id": 0}, {"id": 5}],
)
def test_create_crop_with_invalid_input_returns_422(client, store, change):
    response = client.post("/v1/crops", json={**NEW_CROP, **change})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------- Update ----------


def test_update_crop_changes_only_the_fields_sent(client, store):
    response = client.patch("/v1/crops/1", json={"crop_category_id": 2})

    assert response.status_code == 200
    crop = response.json()
    assert crop["crop_category"]["name"] == "Leafy greens"
    assert crop["name"] == "Basil"


def test_update_crop_to_a_taken_name_returns_409(client, store):
    response = client.patch("/v1/crops/1", json={"name": "Lettuce"})

    assert response.status_code == 409


def test_update_crop_with_a_missing_category_returns_422(client, store):
    response = client.patch("/v1/crops/1", json={"crop_category_id": 999})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_reference"


def test_update_crop_rejects_null(client, store):
    response = client.patch("/v1/crops/1", json={"name": None})

    assert response.status_code == 422


def test_update_missing_crop_returns_404(client, store):
    response = client.patch("/v1/crops/999", json={"name": "X"})

    assert response.status_code == 404


# ---------- Soft delete ----------


def test_delete_crop_returns_204(client, store):
    response = client.delete("/v1/crops/1")

    assert response.status_code == 204
    assert store.crops[1].is_deleted is True
    assert store.commits == 1


def test_deleted_crop_returns_404_and_is_not_listed(client, store):
    client.delete("/v1/crops/1")

    assert client.get("/v1/crops/1").status_code == 404
    assert [c["id"] for c in client.get("/v1/crops").json()["items"]] == [2]


def test_delete_missing_crop_returns_404(client, store):
    response = client.delete("/v1/crops/999")

    assert response.status_code == 404
    assert store.commits == 0


def test_name_of_a_deleted_crop_stays_taken(client, store):
    client.delete("/v1/crops/1")

    response = client.post("/v1/crops", json={**NEW_CROP, "name": "Basil"})

    assert response.status_code == 409
