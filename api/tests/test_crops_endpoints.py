import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from api.data_access.crops import get_crop_repository
from api.main import app
from api.models import Base, Crop, CropCategory
from api.tests.fake_crop_store import FakeCropStore


@pytest.fixture
def store(client: TestClient) -> FakeCropStore:
    fake = FakeCropStore()
    app.dependency_overrides[get_crop_repository] = lambda: fake
    return fake


def create_crop(client: TestClient, **overrides):
    body = {
        "name": "Basil",
        "crop_category_id": 1,
        "description": "Sweet basil.",
    }
    body.update(overrides)
    return client.post("/v1/crops", json=body)


def error_fields(response) -> set[str]:
    return {d["field"] for d in response.json()["error"]["details"]}


def test_create_returns_201_with_location_and_category(client, store):
    response = create_crop(client)

    assert response.status_code == 201
    assert response.headers["location"].endswith("/v1/crops/1")
    body = response.json()
    assert body["name"] == "Basil"
    assert body["crop_category"] == {"id": 1, "name": "Herbs"}
    assert body["created_at"] == body["updated_at"]


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"name": "   "}, "body.name"),
        ({"name": "x" * 101}, "body.name"),
        ({"description": ""}, "body.description"),
        ({"crop_category_id": 0}, "body.crop_category_id"),
        ({"crop_category_id": 2**63}, "body.crop_category_id"),
        ({"id": 5}, "body.id"),
    ],
)
def test_create_rejects_invalid_input(client, store, overrides, field):
    response = create_crop(client, **overrides)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert field in error_fields(response)


def test_create_rejects_missing_fields(client, store):
    response = client.post("/v1/crops", json={})

    assert response.status_code == 422
    assert error_fields(response) == {
        "body.name",
        "body.crop_category_id",
        "body.description",
    }


def test_create_with_unknown_category_is_422(client, store):
    response = create_crop(client, crop_category_id=99)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_create_with_taken_name_is_409(client, store):
    create_crop(client)

    response = create_crop(client)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_get_returns_the_crop(client, store):
    create_crop(client)

    response = client.get("/v1/crops/1")

    assert response.status_code == 200
    assert response.json()["name"] == "Basil"


def test_get_missing_crop_is_404(client, store):
    response = client.get("/v1/crops/42")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Crop 42 does not exist."


@pytest.mark.parametrize("crop_id", ["0", "-1", "abc"])
def test_get_with_invalid_id_is_422(client, store, crop_id):
    response = client.get(f"/v1/crops/{crop_id}")

    assert response.status_code == 422
    assert "path.crop_id" in error_fields(response)


def test_list_paginates_and_filters(client, store):
    create_crop(client, name="Basil")
    create_crop(client, name="Mint")
    create_crop(client, name="Lettuce", crop_category_id=2)

    everything = client.get("/v1/crops").json()
    herbs = client.get("/v1/crops", params={"category_id": 1}).json()
    by_name = client.get("/v1/crops", params={"name": "BAS"}).json()
    second = client.get("/v1/crops", params={"limit": 1, "offset": 1}).json()

    assert everything["total"] == 3
    assert [c["name"] for c in herbs["items"]] == ["Basil", "Mint"]
    assert herbs["total"] == 2
    assert [c["name"] for c in by_name["items"]] == ["Basil"]
    assert [c["name"] for c in second["items"]] == ["Mint"]
    assert second["total"] == 3


def test_list_rejects_bad_filters(client, store):
    response = client.get("/v1/crops", params={"category_id": 0, "limit": 500})

    assert response.status_code == 422
    assert error_fields(response) == {"query.category_id", "query.limit"}


def test_patch_changes_only_the_fields_sent(client, store):
    create_crop(client)

    response = client.patch("/v1/crops/1", json={"description": "Fresh."})

    assert response.status_code == 200
    assert response.json()["description"] == "Fresh."
    assert response.json()["name"] == "Basil"


@pytest.mark.parametrize(
    "body",
    [{}, {"name": None}, {"created_at": 1}, {"crop_category_id": "x"}],
)
def test_patch_rejects_invalid_bodies(client, store, body):
    create_crop(client)

    response = client.patch("/v1/crops/1", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_patch_missing_crop_is_404(client, store):
    response = client.patch("/v1/crops/42", json={"name": "Mint"})

    assert response.status_code == 404


def test_patch_to_a_taken_name_is_409(client, store):
    create_crop(client, name="Basil")
    create_crop(client, name="Mint")

    response = client.patch("/v1/crops/2", json={"name": "Basil"})

    assert response.status_code == 409


def test_patch_to_an_unknown_category_is_422(client, store):
    create_crop(client)

    response = client.patch("/v1/crops/1", json={"crop_category_id": 99})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unprocessable"


def test_delete_returns_204_and_hides_the_crop(client, store):
    create_crop(client)

    response = client.delete("/v1/crops/1")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/v1/crops/1").status_code == 404
    assert client.get("/v1/crops").json()["items"] == []
    assert store.crops[1].is_deleted is True


def test_delete_missing_crop_is_404(client, store):
    assert client.delete("/v1/crops/42").status_code == 404


def test_soft_delete_filter_hides_deleted_crops_by_default():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            session.add(
                CropCategory(
                    id=1,
                    name="Herbs",
                    description="Herb crops.",
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                )
            )

            session.add_all(
                [
                    Crop(
                        id=1,
                        name="Basil",
                        crop_category_id=1,
                        description="Active crop.",
                        created_at=1,
                        updated_at=1,
                        is_deleted=False,
                    ),
                    Crop(
                        id=2,
                        name="Mint",
                        crop_category_id=1,
                        description="Deleted crop.",
                        created_at=1,
                        updated_at=1,
                        is_deleted=True,
                    ),
                ]
            )
            session.commit()

            visible_crops = session.scalars(select(Crop)).all()
            all_crops = session.scalars(
                select(Crop).execution_options(include_deleted=True)
            ).all()

            assert [crop.name for crop in visible_crops] == ["Basil"]
            assert {crop.name for crop in all_crops} == {"Basil", "Mint"}
    finally:
        engine.dispose()
