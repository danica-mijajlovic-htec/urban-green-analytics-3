from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.data_access.farm import get_farm_repository
from api.errors import ConflictError
from api.main import app

CITIES = {
    1: SimpleNamespace(id=1, name="Berlin", region="Berlin", country="Germany"),
    2: SimpleNamespace(id=2, name="Munich", region="Bavaria", country="Germany"),
}
INFRASTRUCTURE_IDS = {"Greenhouse": 1, "Warehouse": 2}
GROWING_SYSTEM_IDS = {"Hydroponics": 1, "Aquaponics": 2}
INFRASTRUCTURE_NAMES = {1: "Greenhouse", 2: "Warehouse"}
GROWING_SYSTEM_NAMES = {1: "Hydroponics", 2: "Aquaponics"}


def link(farm: SimpleNamespace) -> SimpleNamespace:
    """Point the farm at its city and types, as the model does."""
    farm.city = CITIES[farm.city_id]
    farm.infrastructure_type = SimpleNamespace(
        name=INFRASTRUCTURE_NAMES[farm.infrastructure_type_id]
    )
    farm.growing_system_type = SimpleNamespace(
        name=GROWING_SYSTEM_NAMES[farm.growing_system_type_id]
    )
    return farm


def make_farm(farm_id: int, name: str, city_id: int) -> SimpleNamespace:
    return link(
        SimpleNamespace(
            id=farm_id,
            name=name,
            street_address="Main Street 1",
            city_id=city_id,
            latitude=52.5,
            longitude=13.4,
            infrastructure_type_id=1,
            growing_system_type_id=1,
            floor_area_sq_m=500,
            growing_beds=40,
            created_at=1000,
            updated_at=1000,
        )
    )


class FakeFarmRepository:
    def __init__(self) -> None:
        self.farms = {
            1: make_farm(1, "Farm One", city_id=1),
            2: make_farm(2, "Farm Two", city_id=2),
        }
        self.list_calls: list[tuple[int, int, int | None]] = []

    def list_farms(self, limit: int, offset: int, city_id: int | None):
        self.list_calls.append((limit, offset, city_id))
        rows = [
            farm
            for farm in self.farms.values()
            if city_id is None or farm.city_id == city_id
        ]
        return rows[offset : offset + limit], len(rows)

    def get_farm(self, farm_id: int):
        return self.farms.get(farm_id)

    def city_exists(self, city_id: int) -> bool:
        return city_id in CITIES

    def find_infrastructure_type_id(self, name: str):
        return INFRASTRUCTURE_IDS.get(name)

    def find_growing_system_type_id(self, name: str):
        return GROWING_SYSTEM_IDS.get(name)

    def _check_name(self, name: str, farm_id: int | None = None) -> None:
        for farm in self.farms.values():
            if farm.name == name and farm.id != farm_id:
                raise ConflictError("A farm with this name already exists.")

    def add_farm(self, values):
        self._check_name(values["name"])
        farm = SimpleNamespace(
            id=max(self.farms) + 1, created_at=1000, updated_at=1000, **values
        )
        self.farms[farm.id] = link(farm)
        return farm

    def update_farm(self, farm, changes):
        if "name" in changes:
            self._check_name(changes["name"], farm.id)
        for column, value in changes.items():
            setattr(farm, column, value)
        farm.updated_at = 2000
        return link(farm)

    def delete_farm(self, farm) -> None:
        del self.farms[farm.id]


@pytest.fixture
def repository(client: TestClient) -> FakeFarmRepository:
    fake = FakeFarmRepository()
    app.dependency_overrides[get_farm_repository] = lambda: fake
    return fake


FARM_ONE = {
    "id": 1,
    "name": "Farm One",
    "street_address": "Main Street 1",
    "city": {"id": 1, "name": "Berlin", "region": "Berlin", "country": "Germany"},
    "latitude": 52.5,
    "longitude": 13.4,
    "infrastructure_type": "Greenhouse",
    "growing_system_type": "Hydroponics",
    "floor_area_sq_m": 500,
    "growing_beds": 40,
    "created_at": 1000,
    "updated_at": 1000,
}

NEW_FARM = {
    "name": "Farm Three",
    "street_address": "Side Street 2",
    "city_id": 2,
    "latitude": 48.1,
    "longitude": 11.6,
    "infrastructure_type": "Warehouse",
    "growing_system_type": "Aquaponics",
    "floor_area_sq_m": 800,
    "growing_beds": 60,
}


# GET /farms


def test_list_returns_a_page_of_farms(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms?limit=1")

    assert response.status_code == 200
    assert response.json() == {
        "items": [FARM_ONE],
        "total": 2,
        "limit": 1,
        "offset": 0,
    }


def test_list_filters_by_city(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms?city_id=2")

    assert response.status_code == 200
    assert [farm["name"] for farm in response.json()["items"]] == ["Farm Two"]
    assert repository.list_calls == [(20, 0, 2)]


def test_list_rejects_unknown_city(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms?city_id=99")

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"


def test_list_rejects_invalid_city_id(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms?city_id=0")

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"


# GET /farms/{id}


def test_get_returns_the_farm(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms/1")

    assert response.status_code == 200
    assert response.json() == FARM_ONE


def test_get_missing_farm_is_404(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.get("/v1/farms/99")

    assert response.status_code == 404
    assert response.json()["detail"] == "Farm 99 does not exist."


# POST /farms


def test_create_returns_the_new_farm(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.post("/v1/farms", json=NEW_FARM)

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 3
    assert body["city"]["name"] == "Munich"
    assert body["infrastructure_type"] == "Warehouse"
    assert body["growing_system_type"] == "Aquaponics"
    assert repository.farms[3].infrastructure_type_id == 2
    assert repository.farms[3].growing_system_type_id == 2


def test_create_with_taken_name_is_409(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.post("/v1/farms", json={**NEW_FARM, "name": "Farm One"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("city_id", 99),
        ("infrastructure_type", "Spaceship"),
        ("growing_system_type", "Soil"),
    ],
)
def test_create_with_unknown_reference_is_422(
    client: TestClient,
    repository: FakeFarmRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/farms", json={**NEW_FARM, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Unknown reference"
    assert 3 not in repository.farms


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", 91),
        ("longitude", -181),
        ("floor_area_sq_m", 0),
        ("growing_beds", -1),
        ("name", "   "),
        ("street_address", "x" * 201),
    ],
)
def test_create_rejects_invalid_values(
    client: TestClient,
    repository: FakeFarmRepository,
    field: str,
    value: object,
) -> None:
    response = client.post("/v1/farms", json={**NEW_FARM, field: value})

    assert response.status_code == 422
    assert response.json()["title"] == "Invalid request"
    assert 3 not in repository.farms


def test_create_rejects_unknown_fields(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.post("/v1/farms", json={**NEW_FARM, "owner": "Ana"})

    assert response.status_code == 422


# PATCH /farms/{id}


def test_update_changes_only_the_sent_fields(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch("/v1/farms/1", json={"growing_beds": 50})

    assert response.status_code == 200
    assert response.json() == {**FARM_ONE, "growing_beds": 50, "updated_at": 2000}


def test_update_can_change_city_and_types(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch(
        "/v1/farms/1",
        json={
            "city_id": 2,
            "infrastructure_type": "Warehouse",
            "growing_system_type": "Aquaponics",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["city"]["name"] == "Munich"
    assert body["infrastructure_type"] == "Warehouse"
    assert body["growing_system_type"] == "Aquaponics"


def test_update_missing_farm_is_404(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch("/v1/farms/99", json={"growing_beds": 50})

    assert response.status_code == 404


def test_update_to_taken_name_is_409(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch("/v1/farms/1", json={"name": "Farm Two"})

    assert response.status_code == 409


def test_update_with_unknown_city_is_422(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch("/v1/farms/1", json={"city_id": 99})

    assert response.status_code == 422
    assert repository.farms[1].city_id == 1


def test_update_rejects_null(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.patch("/v1/farms/1", json={"growing_beds": None})

    assert response.status_code == 422
    assert repository.farms[1].growing_beds == 40


# DELETE /farms/{id}


def test_delete_removes_the_farm(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.delete("/v1/farms/1")

    assert response.status_code == 204
    assert client.get("/v1/farms/1").status_code == 404


def test_delete_missing_farm_is_404(
    client: TestClient, repository: FakeFarmRepository
) -> None:
    response = client.delete("/v1/farms/99")

    assert response.status_code == 404
