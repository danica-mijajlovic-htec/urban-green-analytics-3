from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.harvest import get_harvest_repository
from api.main import app

FARMS = {1: "Farm One", 2: "Farm Two"}
CROPS = {1: "Basil", 2: "Arugula"}
GRADE_IDS = {"Grade A": 1, "Grade B": 2}
GRADE_NAMES = {1: "Grade A", 2: "Grade B"}
FAR_FUTURE = 9_999_999_999


def link(harvest: SimpleNamespace) -> SimpleNamespace:
    harvest.farm = SimpleNamespace(id=harvest.farm_id, name=FARMS[harvest.farm_id])
    harvest.crop = SimpleNamespace(id=harvest.crop_id, name=CROPS[harvest.crop_id])
    harvest.quality_grade = SimpleNamespace(name=GRADE_NAMES[harvest.quality_grade_id])
    return harvest


def make_harvest(
    harvest_id: int, farm_id: int, crop_id: int, grade_id: int, weight: float, at: int
) -> SimpleNamespace:
    return link(
        SimpleNamespace(
            id=harvest_id,
            farm_id=farm_id,
            crop_id=crop_id,
            quality_grade_id=grade_id,
            weight_kg=weight,
            harvested_at=at,
            created_at=at + 100,
            updated_at=at + 100,
        )
    )


class FakeHarvestRepository:
    def __init__(self) -> None:
        self.harvests = {
            1: make_harvest(1, farm_id=1, crop_id=1, grade_id=1, weight=10, at=1000),
            2: make_harvest(2, farm_id=1, crop_id=2, grade_id=2, weight=30, at=3000),
            3: make_harvest(3, farm_id=2, crop_id=1, grade_id=1, weight=20, at=2000),
        }
        self.list_calls: list[dict] = []

    def list_harvests(self, **query):
        self.list_calls.append(query)
        rows = list(self.harvests.values())
        return rows[query["offset"] : query["offset"] + query["limit"]], len(rows)

    def get_harvest(self, harvest_id: int):
        return self.harvests.get(harvest_id)

    def farm_exists(self, farm_id: int) -> bool:
        return farm_id in FARMS

    def crop_exists(self, crop_id: int) -> bool:
        return crop_id in CROPS

    def find_quality_grade_id(self, name: str):
        return GRADE_IDS.get(name)

    def add_harvest(self, values):
        harvest = SimpleNamespace(
            id=max(self.harvests) + 1, created_at=5000, updated_at=5000, **values
        )
        self.harvests[harvest.id] = link(harvest)
        return harvest

    def update_harvest(self, harvest, changes):
        for column, value in changes.items():
            setattr(harvest, column, value)
        harvest.updated_at = 6000
        return link(harvest)

    def delete_harvest(self, harvest) -> None:
        del self.harvests[harvest.id]


@pytest.fixture
def repository(client: TestClient) -> FakeHarvestRepository:
    fake = FakeHarvestRepository()
    app.dependency_overrides[get_harvest_repository] = lambda: fake
    return fake


HARVEST_ONE = {
    "id": 1,
    "farm": {"id": 1, "name": "Farm One"},
    "crop": {"id": 1, "name": "Basil"},
    "quality_grade": "Grade A",
    "weight_kg": 10.0,
    "harvested_at": 1000,
    "created_at": 1100,
    "updated_at": 1100,
}

NEW_HARVEST = {
    "farm_id": 2,
    "crop_id": 2,
    "quality_grade": "Grade B",
    "weight_kg": 12.5,
    "harvested_at": 4000,
}


# The list: filters, sorting and paging


def test_list_returns_a_page_newest_first_by_default(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.get("/v1/harvests?limit=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [HARVEST_ONE],
        "total": 3,
        "limit": 1,
        "offset": 0,
    }
    assert repository.list_calls[0]["sort"] == "-harvested_at"


def test_list_passes_every_filter_to_the_repository(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.get(
        "/v1/harvests?farm_id=1&crop_id=2&quality_grade=Grade%20B"
        "&harvested_from=100&harvested_to=200&sort=weight_kg&limit=5&offset=10"
    )

    assert response.status_code == 200
    assert repository.list_calls == [
        {
            "limit": 5,
            "offset": 10,
            "sort": "weight_kg",
            "farm_id": 1,
            "crop_id": 2,
            "quality_grade_id": 2,
            "harvested_from": 100,
            "harvested_to": 200,
        }
    ]


@pytest.mark.parametrize(
    "query", ["farm_id=99", "crop_id=99", "quality_grade=Grade%20Z"]
)
def test_list_rejects_unknown_filter_values(
    client: TestClient, repository: FakeHarvestRepository, query: str
) -> None:
    response = client.get(f"/v1/harvests?{query}")

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


@pytest.mark.parametrize(
    "query",
    [
        "sort=id",
        "harvested_from=200&harvested_to=100",
        "farmid=1",
        "limit=101",
        "farm_id=0",
    ],
)
def test_list_rejects_invalid_parameters(
    client: TestClient, repository: FakeHarvestRepository, query: str
) -> None:
    response = client.get(f"/v1/harvests?{query}")

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"
    assert repository.list_calls == []


# One harvest


def test_get_returns_the_harvest(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.get("/v1/harvests/1")

    assert response.status_code == 200
    assert response.json() == HARVEST_ONE


def test_get_missing_harvest_is_404(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.get("/v1/harvests/99")

    assert response.status_code == 404
    assert response.json()["detail"] == "Harvest 99 does not exist."


# Create: what the client may set


def test_create_takes_harvested_at_from_the_client_and_created_at_from_the_api(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.post("/v1/harvests", json=NEW_HARVEST)

    assert response.status_code == 201
    body = response.json()
    assert body["harvested_at"] == 4000
    assert body["created_at"] == 5000
    assert body["farm"] == {"id": 2, "name": "Farm Two"}
    assert body["quality_grade"] == "Grade B"
    assert repository.harvests[4].quality_grade_id == 2


@pytest.mark.parametrize("field", ["created_at", "updated_at", "id", "is_deleted"])
def test_create_rejects_fields_the_api_sets(
    client: TestClient, repository: FakeHarvestRepository, field: str
) -> None:
    response = client.post("/v1/harvests", json={**NEW_HARVEST, field: 1})

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == f"body.{field}"
    assert 4 not in repository.harvests


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("harvested_at", FAR_FUTURE),
        ("harvested_at", 0),
        ("weight_kg", 0),
        ("weight_kg", 1.234),
        ("quality_grade", ""),
        ("farm_id", 0),
    ],
)
def test_create_rejects_invalid_values(
    client: TestClient,
    repository: FakeHarvestRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/harvests", json={**NEW_HARVEST, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"
    assert 4 not in repository.harvests


@pytest.mark.parametrize(
    ("field", "value"),
    [("farm_id", 99), ("crop_id", 99), ("quality_grade", "Grade Z")],
)
def test_create_with_unknown_reference_is_422(
    client: TestClient,
    repository: FakeHarvestRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/harvests", json={**NEW_HARVEST, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"
    assert 4 not in repository.harvests


# Update: what the client may change


def test_update_changes_only_the_sent_fields(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.patch("/v1/harvests/1", json={"weight_kg": 11})

    assert response.status_code == 200
    assert response.json() == {**HARVEST_ONE, "weight_kg": 11.0, "updated_at": 6000}


def test_update_can_change_grade_and_harvest_time(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.patch(
        "/v1/harvests/1", json={"quality_grade": "Grade B", "harvested_at": 900}
    )

    assert response.status_code == 200
    assert response.json()["quality_grade"] == "Grade B"
    assert response.json()["harvested_at"] == 900


@pytest.mark.parametrize("field", ["farm_id", "crop_id", "created_at", "updated_at"])
def test_update_rejects_fields_that_never_change(
    client: TestClient, repository: FakeHarvestRepository, field: str
) -> None:
    response = client.patch("/v1/harvests/1", json={field: 2})

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == f"body.{field}"
    assert repository.harvests[1].updated_at == 1100


def test_update_rejects_a_harvest_time_after_it_was_logged(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.patch("/v1/harvests/1", json={"harvested_at": 1101})

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid value"
    assert repository.harvests[1].harvested_at == 1000


@pytest.mark.parametrize(
    "body",
    [
        {"harvested_at": FAR_FUTURE},
        {"weight_kg": None},
        {"quality_grade": "Grade Z"},
    ],
)
def test_update_rejects_invalid_changes(
    client: TestClient, repository: FakeHarvestRepository, body: dict[str, object]
) -> None:
    response = client.patch("/v1/harvests/1", json=body)

    assert response.status_code == 422
    assert repository.harvests[1].updated_at == 1100


def test_update_missing_harvest_is_404(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.patch("/v1/harvests/99", json={"weight_kg": 11})

    assert response.status_code == 404


# Delete


def test_delete_removes_the_harvest(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.delete("/v1/harvests/1")

    assert response.status_code == 204
    assert client.get("/v1/harvests/1").status_code == 404


def test_delete_missing_harvest_is_404(
    client: TestClient, repository: FakeHarvestRepository
) -> None:
    response = client.delete("/v1/harvests/99")

    assert response.status_code == 404
