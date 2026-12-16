import pytest
from fastapi.testclient import TestClient

from api.data_access.farms import get_farm_repository
from api.main import app
from api.models import City, Farm, GrowingSystemType, InfrastructureType, Sensor

BERLIN = City(id=4, name="Berlin", region="Berlin", country="Germany")
MUNICH = City(id=5, name="Munich", region="Bavaria", country="Germany")
INFRA = InfrastructureType(id=2, name="Aeroponic Facility", description="-")
GROWING = GrowingSystemType(id=1, name="Hydroponic", description="-")

NEW_FARM = {
    "name": "UG Farm 101",
    "location": {
        "street_address": "Torstrasse 1",
        "city_id": 4,
        "latitude": 52.52,
        "longitude": 13.405,
    },
    "infrastructure_type_id": 2,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 450,
    "growing_beds": 30,
}


def make_farm(farm_id: int, name: str, city: City = BERLIN) -> Farm:
    return Farm(
        id=farm_id,
        name=name,
        street_address="Torstrasse 1",
        city_id=city.id,
        latitude=52.52,
        longitude=13.405,
        infrastructure_type_id=INFRA.id,
        growing_system_type_id=GROWING.id,
        floor_area_sq_m=450,
        growing_beds=30,
        created_at=1797249600,
        updated_at=1797249600,
        is_deleted=False,
        city=city,
        infrastructure_type=INFRA,
        growing_system_type=GROWING,
    )


def make_sensor(sensor_id: int, farm_id: int) -> Sensor:
    return Sensor(
        id=sensor_id,
        farm_id=farm_id,
        sensor_type_id=1,
        serial_number=f"SN-{sensor_id}",
        is_deleted=False,
    )


class FakeFarmStore:
    def __init__(self):
        self.farms: dict[int, Farm] = {}
        self.sensors: list[Sensor] = []
        self.cities = {BERLIN.id: BERLIN, MUNICH.id: MUNICH}
        self.references = {
            "city": set(self.cities),
            "infrastructure_type": {INFRA.id},
            "growing_system_type": {GROWING.id},
        }
        self.commits = 0

    def put(self, farm: Farm) -> None:
        self.farms[farm.id] = farm

    def list(self, filters, page):
        farms = [f for f in self.farms.values() if not f.is_deleted]
        if filters.name:
            farms = [f for f in farms if filters.name.lower() in f.name.lower()]
        if filters.city_id is not None:
            farms = [f for f in farms if f.city_id == filters.city_id]
        return farms[page.offset : page.offset + page.limit], len(farms)

    def get(self, farm_id):
        farm = self.farms.get(farm_id)
        return farm if farm is not None and not farm.is_deleted else None

    def name_taken(self, name, exclude_id=None):
        # Like the real database: deleted farms keep their names.
        return any(f.name == name and f.id != exclude_id for f in self.farms.values())

    def reference_exists(self, kind, ref_id):
        return ref_id in self.references.get(kind, set())

    def create(self, values):
        farm = Farm(**values)
        farm.id = max(self.farms, default=0) + 1
        farm.is_deleted = False
        farm.created_at = farm.updated_at = 1797249600
        self.put(farm)
        return farm.id

    def update(self, farm_id, changes):
        for field, value in changes.items():
            setattr(self.farms[farm_id], field, value)

    def mark_deleted(self, farm_id):
        self.farms[farm_id].is_deleted = True

    def mark_sensors_deleted(self, farm_id):
        for sensor in self.sensors:
            if sensor.farm_id == farm_id:
                sensor.is_deleted = True

    def commit(self):
        # Like the database after a commit: related rows follow the ids.
        for farm in self.farms.values():
            farm.city = self.cities[farm.city_id]
            farm.infrastructure_type = INFRA
            farm.growing_system_type = GROWING
        self.commits += 1


@pytest.fixture
def store(client: TestClient) -> FakeFarmStore:
    fake = FakeFarmStore()
    fake.put(make_farm(1, "UG Farm 001"))
    fake.put(make_farm(2, "UG Farm 002"))
    fake.put(make_farm(3, "Munich Greens", city=MUNICH))
    fake.sensors = [make_sensor(10, 1), make_sensor(11, 1), make_sensor(20, 2)]
    app.dependency_overrides[get_farm_repository] = lambda: fake
    return fake


# ---------- List ----------


def test_list_farms_returns_a_page(client, store):
    body = client.get("/v1/farms").json()

    assert [farm["id"] for farm in body["items"]] == [1, 2, 3]
    assert body["total"] == 3
    assert body["limit"] == 25
    assert body["offset"] == 0


def test_list_farms_is_paginated(client, store):
    body = client.get("/v1/farms?limit=1&offset=1").json()

    assert [farm["id"] for farm in body["items"]] == [2]
    assert body["total"] == 3
    assert body["limit"] == 1
    assert body["offset"] == 1


def test_list_farms_filters_by_city(client, store):
    body = client.get("/v1/farms?city_id=5").json()

    assert [farm["id"] for farm in body["items"]] == [3]
    assert body["total"] == 1


def test_list_farms_filters_by_part_of_the_name(client, store):
    body = client.get("/v1/farms?name=ug farm").json()

    assert [farm["id"] for farm in body["items"]] == [1, 2]


def test_list_farms_rejects_a_limit_over_the_maximum(client, store):
    response = client.get("/v1/farms?limit=101")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# ---------- Get ----------


def test_get_farm_returns_the_api_shape(client, store):
    response = client.get("/v1/farms/1")

    assert response.status_code == 200
    farm = response.json()
    assert farm["name"] == "UG Farm 001"
    assert farm["location"]["city"]["name"] == "Berlin"
    assert farm["infrastructure_type"] == {"id": 2, "name": "Aeroponic Facility"}
    assert farm["created_at"] == "2026-12-14T12:00:00Z"
    assert "city_id" not in farm
    assert "is_deleted" not in farm


def test_get_missing_farm_returns_404(client, store):
    response = client.get("/v1/farms/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# ---------- Create ----------


def test_create_farm_returns_201_and_the_new_farm(client, store):
    response = client.post("/v1/farms", json=NEW_FARM)

    assert response.status_code == 201
    farm = response.json()
    assert farm["id"] == 4
    assert farm["name"] == "UG Farm 101"
    assert farm["location"]["city"]["name"] == "Berlin"
    assert store.commits == 1


def test_create_farm_with_a_taken_name_returns_409(client, store):
    response = client.post("/v1/farms", json={**NEW_FARM, "name": "UG Farm 001"})

    assert response.status_code == 409
    assert response.json()["error"]["details"][0]["field"] == "name"
    assert store.commits == 0


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (
            {"location": {**NEW_FARM["location"], "city_id": 999}},
            "location.city_id",
        ),
        ({"infrastructure_type_id": 999}, "infrastructure_type_id"),
        ({"growing_system_type_id": 999}, "growing_system_type_id"),
    ],
)
def test_create_farm_with_a_missing_reference_returns_422(client, store, change, field):
    response = client.post("/v1/farms", json={**NEW_FARM, **change})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_reference"
    assert error["details"][0]["field"] == field
    assert store.commits == 0


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"floor_area_sq_m": 0},
        {"location": {**NEW_FARM["location"], "latitude": 91}},
        {"id": 99},
        {"created_at": "2026-01-01T00:00:00Z"},
    ],
)
def test_create_farm_with_invalid_input_returns_422(client, store, change):
    response = client.post("/v1/farms", json={**NEW_FARM, **change})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert store.commits == 0


# ---------- Update ----------


def test_update_farm_changes_only_the_fields_sent(client, store):
    response = client.patch("/v1/farms/1", json={"growing_beds": 40})

    assert response.status_code == 200
    farm = response.json()
    assert farm["growing_beds"] == 40
    assert farm["name"] == "UG Farm 001"
    assert store.commits == 1


def test_update_farm_can_move_it_to_another_city(client, store):
    response = client.patch("/v1/farms/1", json={"location": {"city_id": 5}})

    assert response.status_code == 200
    location = response.json()["location"]
    assert location["city"]["name"] == "Munich"
    assert location["street_address"] == "Torstrasse 1"


def test_update_farm_can_keep_its_own_name(client, store):
    response = client.patch("/v1/farms/1", json={"name": "UG Farm 001"})

    assert response.status_code == 200


def test_update_farm_to_a_taken_name_returns_409(client, store):
    response = client.patch("/v1/farms/1", json={"name": "UG Farm 002"})

    assert response.status_code == 409
    assert store.commits == 0


def test_update_farm_with_a_missing_city_returns_422(client, store):
    response = client.patch("/v1/farms/1", json={"location": {"city_id": 999}})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_reference"
    assert store.commits == 0


@pytest.mark.parametrize(
    "body",
    [{"name": None}, {"growing_beds": 0}, {"created_at": 0}],
)
def test_update_farm_with_invalid_input_returns_422(client, store, body):
    response = client.patch("/v1/farms/1", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert store.commits == 0


def test_update_missing_farm_returns_404(client, store):
    response = client.patch("/v1/farms/999", json={"growing_beds": 40})

    assert response.status_code == 404


# ---------- Soft delete ----------


def test_delete_farm_returns_204_without_a_body(client, store):
    response = client.delete("/v1/farms/1")

    assert response.status_code == 204
    assert response.content == b""


def test_deleted_farm_returns_404(client, store):
    client.delete("/v1/farms/1")

    response = client.get("/v1/farms/1")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_deleted_farm_is_not_listed(client, store):
    client.delete("/v1/farms/1")

    body = client.get("/v1/farms").json()

    assert [farm["id"] for farm in body["items"]] == [2, 3]
    assert body["total"] == 2


def test_delete_keeps_the_row_and_marks_it_deleted(client, store):
    client.delete("/v1/farms/1")

    assert 1 in store.farms
    assert store.farms[1].is_deleted is True


def test_delete_farm_also_deletes_its_sensors(client, store):
    client.delete("/v1/farms/1")

    deleted = {s.id for s in store.sensors if s.is_deleted}
    assert deleted == {10, 11}


def test_delete_farm_leaves_other_farms_sensors_alone(client, store):
    client.delete("/v1/farms/1")

    other = next(s for s in store.sensors if s.id == 20)
    assert other.is_deleted is False


def test_delete_farm_and_sensors_are_saved_in_one_commit(client, store):
    client.delete("/v1/farms/1")

    assert store.commits == 1


def test_delete_missing_farm_returns_404_and_saves_nothing(client, store):
    response = client.delete("/v1/farms/999")

    assert response.status_code == 404
    assert store.commits == 0


def test_deleting_twice_returns_404_the_second_time(client, store):
    assert client.delete("/v1/farms/1").status_code == 204
    assert client.delete("/v1/farms/1").status_code == 404


def test_deleted_farm_cannot_be_updated(client, store):
    client.delete("/v1/farms/1")

    response = client.patch("/v1/farms/1", json={"growing_beds": 40})

    assert response.status_code == 404


def test_name_of_a_deleted_farm_stays_taken(client, store):
    client.delete("/v1/farms/1")

    response = client.post("/v1/farms", json={**NEW_FARM, "name": "UG Farm 001"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


TOO_LARGE_ID = 2**63


def test_farm_id_too_large_for_the_database_returns_422(client, store):
    response = client.get(f"/v1/farms/{TOO_LARGE_ID}")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_filter_id_too_large_for_the_database_returns_422(client, store):
    response = client.get(f"/v1/farms?city_id={TOO_LARGE_ID}")

    assert response.status_code == 422


def test_offset_too_large_for_the_database_returns_422(client, store):
    response = client.get(f"/v1/farms?offset={TOO_LARGE_ID}")

    assert response.status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"location": {**NEW_FARM["location"], "city_id": TOO_LARGE_ID}},
        {"infrastructure_type_id": TOO_LARGE_ID},
    ],
)
def test_numbers_too_large_for_the_database_return_422(client, store, change):
    response = client.post("/v1/farms", json={**NEW_FARM, **change})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert store.commits == 0
