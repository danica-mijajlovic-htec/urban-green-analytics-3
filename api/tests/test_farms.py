from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from api.data_access.farms import get_farm_repository
from api.main import API_V1_PREFIX

pytestmark = pytest.mark.usefixtures("fixed_clock")

VALID = {
    "name": "UG Farm 001",
    "street_address": "Gierschnerplatz 111",
    "city_id": 1,
    "latitude": 52.559075,
    "longitude": 13.312068,
    "infrastructure_type_id": 1,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 2031,
    "growing_beds": 640,
}
BERLIN = {"id": 1, "name": "Berlin", "region": "Berlin", "country": "Germany"}
MUNICH = {"id": 2, "name": "Munich", "region": "Bavaria", "country": "Germany"}
INFRASTRUCTURE = {"id": 1, "name": "Aeroponic Facility"}
GROWING_SYSTEM = {"id": 1, "name": "Vertical Farming"}
REFERENCES = [
    ("city_id", "City"),
    ("infrastructure_type_id", "Infrastructure type"),
    ("growing_system_type_id", "Growing system type"),
]


class FakeFarmStore:
    cities = {1: SimpleNamespace(**BERLIN), 2: SimpleNamespace(**MUNICH)}
    infrastructure_types = {1: SimpleNamespace(**INFRASTRUCTURE)}
    growing_system_types = {1: SimpleNamespace(**GROWING_SYSTEM)}

    def __init__(self):
        self.rows = {}
        self.list_calls = []
        self.deleted = []

    def _view(self, row):
        return SimpleNamespace(
            **row,
            city=self.cities[row["city_id"]],
            infrastructure_type=self.infrastructure_types[
                row["infrastructure_type_id"]
            ],
            growing_system_type=self.growing_system_types[
                row["growing_system_type_id"]
            ],
        )

    def list_farms(self, limit, offset, city_id):
        self.list_calls.append((limit, offset, city_id))
        rows = [
            row
            for row in self.rows.values()
            if not row["is_deleted"] and city_id in (None, row["city_id"])
        ]
        return [self._view(row) for row in rows[offset : offset + limit]], len(rows)

    def get_farm(self, farm_id):
        row = self.rows.get(farm_id)
        if row is None or row["is_deleted"]:
            return None
        return self._view(row)

    def name_taken(self, name, exclude_id=None):
        return any(
            row["name"] == name and row["id"] != exclude_id
            for row in self.rows.values()
        )

    def city_exists(self, city_id):
        return city_id in self.cities

    def infrastructure_type_exists(self, type_id):
        return type_id in self.infrastructure_types

    def growing_system_type_exists(self, type_id):
        return type_id in self.growing_system_types

    def create_farm(self, values):
        farm_id = len(self.rows) + 1
        self.rows[farm_id] = {**values, "id": farm_id, "is_deleted": False}
        return farm_id

    def update_farm(self, farm_id, changes):
        self.rows[farm_id].update(changes)

    def delete_farm(self, farm_id, now):
        self.deleted.append((farm_id, now))
        self.rows[farm_id].update(is_deleted=True, updated_at=now)


def add_farm(store, name="UG Farm 001", city_id=1, is_deleted=False):
    farm_id = len(store.rows) + 1
    store.rows[farm_id] = {
        "id": farm_id,
        "name": name,
        "street_address": "Gierschnerplatz 111",
        "city_id": city_id,
        "latitude": Decimal("52.559075"),
        "longitude": Decimal("13.312068"),
        "infrastructure_type_id": 1,
        "growing_system_type_id": 1,
        "floor_area_sq_m": 2031,
        "growing_beds": 640,
        "created_at": 100,
        "updated_at": 100,
        "is_deleted": is_deleted,
    }
    return farm_id


@pytest.fixture
def store(client):
    fake = FakeFarmStore()
    client.app.dependency_overrides[get_farm_repository] = lambda: fake
    return fake


def test_list_returns_a_page_with_nested_city_and_types(client, store):
    add_farm(store)

    response = client.get(f"{API_V1_PREFIX}/farms")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "id": 1,
                "name": "UG Farm 001",
                "street_address": "Gierschnerplatz 111",
                "city": BERLIN,
                "latitude": 52.559075,
                "longitude": 13.312068,
                "infrastructure_type": INFRASTRUCTURE,
                "growing_system_type": GROWING_SYSTEM,
                "floor_area_sq_m": 2031,
                "growing_beds": 640,
                "created_at": 100,
                "updated_at": 100,
            }
        ],
        "total": 1,
        "limit": 25,
        "offset": 0,
    }


def test_list_filters_by_city(client, store):
    add_farm(store, name="Berlin farm", city_id=1)
    add_farm(store, name="Munich farm", city_id=2)

    response = client.get(f"{API_V1_PREFIX}/farms?city_id=2")

    body = response.json()
    assert store.list_calls == [(25, 0, 2)]
    assert [farm["name"] for farm in body["items"]] == ["Munich farm"]
    assert body["total"] == 1


def test_list_passes_paging_to_the_store(client, store):
    client.get(f"{API_V1_PREFIX}/farms?limit=10&offset=5")

    assert store.list_calls == [(10, 5, None)]


@pytest.mark.parametrize("query", ["city_id=0", "city_id=abc", "limit=0", "offset=-1"])
def test_list_rejects_bad_query(client, store, query):
    response = client.get(f"{API_V1_PREFIX}/farms?{query}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.list_calls == []


def test_get_returns_the_farm(client, store):
    add_farm(store)

    response = client.get(f"{API_V1_PREFIX}/farms/1")

    assert response.status_code == 200
    assert response.json()["city"] == BERLIN


def test_get_missing_farm_is_404(client, store):
    response = client.get(f"{API_V1_PREFIX}/farms/99")

    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Farm 99 not found",
        "details": None,
    }


@pytest.mark.parametrize("farm_id", ["0", "abc", "9223372036854775808"])
def test_get_rejects_invalid_id(client, store, farm_id):
    response = client.get(f"{API_V1_PREFIX}/farms/{farm_id}")

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_create_returns_201_with_location_and_timestamps(client, store):
    response = client.post(f"{API_V1_PREFIX}/farms", json=VALID)

    body = response.json()
    assert response.status_code == 201
    assert urlsplit(response.headers["location"]).path == (f"{API_V1_PREFIX}/farms/1")
    assert body["name"] == "UG Farm 001"
    assert body["city"] == BERLIN
    assert body["latitude"] == 52.559075
    assert (body["created_at"], body["updated_at"]) == (1000, 1000)


def test_create_with_a_taken_name_is_409(client, store):
    add_farm(store)

    response = client.post(f"{API_V1_PREFIX}/farms", json=VALID)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert len(store.rows) == 1


def test_create_with_the_name_of_a_deleted_farm_is_409(client, store):
    add_farm(store, is_deleted=True)

    assert client.post(f"{API_V1_PREFIX}/farms", json=VALID).status_code == 409


@pytest.mark.parametrize(("field", "label"), REFERENCES)
def test_create_with_unknown_reference_is_422(client, store, field, label):
    response = client.post(f"{API_V1_PREFIX}/farms", json={**VALID, field: 99})

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_reference",
        "message": f"{label} 99 does not exist",
        "details": None,
    }
    assert store.rows == {}


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": "x" * 101},
        {"street_address": ""},
        {"latitude": 91},
        {"latitude": -91},
        {"longitude": 181},
        {"longitude": -181},
        {"floor_area_sq_m": 0},
        {"floor_area_sq_m": 2**31},
        {"growing_beds": 0},
        {"growing_beds": 1.5},
        {"city_id": 0},
        {"unknown": 1},
    ],
)
def test_create_rejects_an_invalid_body(client, store, change):
    response = client.post(f"{API_V1_PREFIX}/farms", json={**VALID, **change})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert store.rows == {}


def test_create_names_every_missing_field(client, store):
    response = client.post(f"{API_V1_PREFIX}/farms", json={})

    fields = {detail["field"] for detail in response.json()["details"]}
    assert fields == {f"body.{name}" for name in VALID}


def test_update_changes_only_the_sent_fields(client, store):
    add_farm(store)

    response = client.patch(f"{API_V1_PREFIX}/farms/1", json={"growing_beds": 700})

    body = response.json()
    assert response.status_code == 200
    assert body["growing_beds"] == 700
    assert body["floor_area_sq_m"] == 2031
    assert body["created_at"] == 100
    assert body["updated_at"] == 1000


def test_update_can_move_a_farm_to_another_city(client, store):
    add_farm(store)

    response = client.patch(f"{API_V1_PREFIX}/farms/1", json={"city_id": 2})

    assert response.json()["city"] == MUNICH


def test_update_keeping_its_own_name_is_allowed(client, store):
    add_farm(store)

    assert (
        client.patch(
            f"{API_V1_PREFIX}/farms/1", json={"name": "UG Farm 001"}
        ).status_code
        == 200
    )


def test_update_to_the_name_of_another_farm_is_409(client, store):
    add_farm(store, name="First")
    add_farm(store, name="Second")

    response = client.patch(f"{API_V1_PREFIX}/farms/1", json={"name": "Second"})

    assert response.status_code == 409
    assert store.rows[1]["name"] == "First"


def test_update_missing_farm_is_404(client, store):
    assert (
        client.patch(f"{API_V1_PREFIX}/farms/99", json={"growing_beds": 1}).status_code
        == 404
    )


@pytest.mark.parametrize(("field", "label"), REFERENCES)
def test_update_with_unknown_reference_is_422(client, store, field, label):
    add_farm(store)

    response = client.patch(f"{API_V1_PREFIX}/farms/1", json={field: 99})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_reference"
    assert store.rows[1]["updated_at"] == 100


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"latitude": None},
        {"latitude": 95},
        {"growing_beds": 0},
        {"id": 5},
        {"is_deleted": True},
    ],
)
def test_update_rejects_an_invalid_body(client, store, body):
    add_farm(store)

    response = client.patch(f"{API_V1_PREFIX}/farms/1", json=body)

    assert response.status_code == 422
    assert store.rows[1]["updated_at"] == 100
    assert store.rows[1]["is_deleted"] is False


def test_delete_returns_204_and_hides_the_farm(client, store):
    add_farm(store)

    response = client.delete(f"{API_V1_PREFIX}/farms/1")

    assert response.status_code == 204
    assert response.content == b""
    assert store.deleted == [(1, 1000)]
    assert client.get(f"{API_V1_PREFIX}/farms/1").status_code == 404


def test_delete_missing_farm_is_404(client, store):
    assert client.delete(f"{API_V1_PREFIX}/farms/99").status_code == 404
    assert store.deleted == []
