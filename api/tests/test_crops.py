from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from api.data_access.crops import get_crop_repository
from api.main import API_V1_PREFIX

pytestmark = pytest.mark.usefixtures("fixed_clock")
VALID = {"name": "Mint", "crop_category_id": 1, "description": "Refreshing herb"}


class FakeCropStore:
    def __init__(self):
        self.categories = {1: "Herbs", 2: "Leafy Greens"}
        self.rows = {}
        self.list_calls = []

    def _view(self, row):
        category = SimpleNamespace(
            id=row["crop_category_id"], name=self.categories[row["crop_category_id"]]
        )
        return SimpleNamespace(**row, crop_category=category)

    def list_crops(self, limit, offset, crop_category_id):
        self.list_calls.append((limit, offset, crop_category_id))
        rows = [
            row
            for row in self.rows.values()
            if not row["is_deleted"]
            and crop_category_id in (None, row["crop_category_id"])
        ]
        return [self._view(row) for row in rows[offset : offset + limit]], len(rows)

    def get_crop(self, crop_id):
        row = self.rows.get(crop_id)
        if row is None or row["is_deleted"]:
            return None
        return self._view(row)

    def name_taken(self, name, exclude_id=None):
        return any(
            row["name"] == name and row["id"] != exclude_id
            for row in self.rows.values()
        )

    def category_exists(self, category_id):
        return category_id in self.categories

    def create_crop(self, values):
        crop_id = len(self.rows) + 1
        self.rows[crop_id] = {**values, "id": crop_id, "is_deleted": False}
        return crop_id

    def update_crop(self, crop_id, changes):
        self.rows[crop_id].update(changes)


def add_crop(store, name="Basil", category_id=1, is_deleted=False):
    crop_id = len(store.rows) + 1
    store.rows[crop_id] = {
        "id": crop_id,
        "name": name,
        "crop_category_id": category_id,
        "description": "Aromatic herb",
        "created_at": 100,
        "updated_at": 100,
        "is_deleted": is_deleted,
    }
    return crop_id


@pytest.fixture
def store(client):
    fake = FakeCropStore()
    client.app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


def test_list_returns_a_page_with_the_category(client, store):
    add_crop(store)

    response = client.get(f"{API_V1_PREFIX}/crops")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 1,
                "name": "Basil",
                "description": "Aromatic herb",
                "crop_category": {"id": 1, "name": "Herbs"},
                "created_at": 100,
                "updated_at": 100,
            }
        ],
        "total": 1,
        "limit": 25,
        "offset": 0,
    }


def test_list_passes_filter_and_paging_to_the_store(client, store):
    client.get(f"{API_V1_PREFIX}/crops?crop_category_id=2&limit=10&offset=5")

    assert store.list_calls == [(10, 5, 2)]


@pytest.mark.parametrize(
    "query", ["crop_category_id=0", "crop_category_id=abc", "limit=0"]
)
def test_list_rejects_bad_query(client, store, query):
    response = client.get(f"{API_V1_PREFIX}/crops?{query}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.list_calls == []


def test_get_returns_the_crop(client, store):
    add_crop(store)

    response = client.get(f"{API_V1_PREFIX}/crops/1")

    assert response.status_code == 200
    assert response.json()["name"] == "Basil"


def test_get_missing_crop_is_404(client, store):
    response = client.get(f"{API_V1_PREFIX}/crops/99")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Crop 99 not found",
        "details": None,
    }


@pytest.mark.parametrize("crop_id", ["0", "abc", "9223372036854775808"])
def test_get_rejects_invalid_id(client, store, crop_id):
    response = client.get(f"{API_V1_PREFIX}/crops/{crop_id}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_create_returns_201_with_location_and_timestamps(client, store):
    response = client.post(f"{API_V1_PREFIX}/crops", json=VALID)

    assert response.status_code == 201
    assert urlsplit(response.headers["location"]).path == (f"{API_V1_PREFIX}/crops/1")
    assert response.json() == {
        "id": 1,
        "name": "Mint",
        "description": "Refreshing herb",
        "crop_category": {"id": 1, "name": "Herbs"},
        "created_at": 1000,
        "updated_at": 1000,
    }


def test_create_with_a_taken_name_is_409(client, store):
    add_crop(store, name="Mint")

    response = client.post(f"{API_V1_PREFIX}/crops", json=VALID)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert len(store.rows) == 1


def test_create_with_the_name_of_a_deleted_crop_is_409(client, store):
    add_crop(store, name="Mint", is_deleted=True)

    assert client.post(f"{API_V1_PREFIX}/crops", json=VALID).status_code == 409


def test_create_with_unknown_category_is_422(client, store):
    response = client.post(
        f"{API_V1_PREFIX}/crops", json={**VALID, "crop_category_id": 99}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_reference"
    assert store.rows == {}


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": "   "},
        {"description": ""},
        {"crop_category_id": 0},
        {"crop_category_id": "x"},
        {"unknown": 1},
    ],
)
def test_create_rejects_an_invalid_body(client, store, change):
    response = client.post(f"{API_V1_PREFIX}/crops", json={**VALID, **change})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.rows == {}


def test_create_names_every_missing_field(client, store):
    response = client.post(f"{API_V1_PREFIX}/crops", json={})

    fields = {detail["field"] for detail in response.json()["details"]}
    assert fields == {"body.name", "body.crop_category_id", "body.description"}


def test_update_changes_only_the_sent_fields(client, store):
    add_crop(store)

    response = client.patch(
        f"{API_V1_PREFIX}/crops/1", json={"description": "New text"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["description"] == "New text"
    assert body["name"] == "Basil"
    assert body["created_at"] == 100
    assert body["updated_at"] == 1000


def test_update_can_move_a_crop_to_another_category(client, store):
    add_crop(store)

    response = client.patch(f"{API_V1_PREFIX}/crops/1", json={"crop_category_id": 2})

    assert response.json()["crop_category"] == {"id": 2, "name": "Leafy Greens"}


def test_update_keeping_its_own_name_is_allowed(client, store):
    add_crop(store)

    assert (
        client.patch(f"{API_V1_PREFIX}/crops/1", json={"name": "Basil"}).status_code
        == 200
    )


def test_update_to_the_name_of_another_crop_is_409(client, store):
    add_crop(store, name="Basil")
    add_crop(store, name="Mint")

    response = client.patch(f"{API_V1_PREFIX}/crops/1", json={"name": "Mint"})

    assert response.status_code == 409
    assert store.rows[1]["name"] == "Basil"


def test_update_missing_crop_is_404(client, store):
    assert (
        client.patch(f"{API_V1_PREFIX}/crops/99", json={"name": "x"}).status_code == 404
    )


def test_update_with_unknown_category_is_422(client, store):
    add_crop(store)

    response = client.patch(f"{API_V1_PREFIX}/crops/1", json={"crop_category_id": 99})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_reference"
    assert store.rows[1]["updated_at"] == 100


@pytest.mark.parametrize(
    "body", [{"name": None}, {"name": ""}, {"id": 5}, {"is_deleted": True}]
)
def test_update_rejects_an_invalid_body(client, store, body):
    add_crop(store)

    response = client.patch(f"{API_V1_PREFIX}/crops/1", json=body)

    assert response.status_code == 422
    assert store.rows[1]["updated_at"] == 100
    assert store.rows[1]["is_deleted"] is False


def test_delete_marks_the_crop_deleted_and_refreshes_updated_at(client, store):
    add_crop(store)

    response = client.delete(f"{API_V1_PREFIX}/crops/1")

    assert response.status_code == 204
    assert response.content == b""
    assert store.rows[1]["is_deleted"] is True
    assert store.rows[1]["updated_at"] == 1000
    assert store.rows[1]["created_at"] == 100
    assert client.get(f"{API_V1_PREFIX}/crops/1").status_code == 404


def test_delete_missing_crop_is_404(client, store):
    assert client.delete(f"{API_V1_PREFIX}/crops/99").status_code == 404
