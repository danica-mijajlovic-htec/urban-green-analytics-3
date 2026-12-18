import itertools

import pytest

from api.services.security import hash_password, verify_password
from api.services.seed_users import SeedError, read_users_file, seed_users

ADMIN = {
    "email": "admin@example.de",
    "full_name": "Ana Admin",
    "role": "admin",
    "assigned_farms": "",
    "initial_password": "urbangreen",
}
MANAGER = {
    "email": "manager@example.de",
    "full_name": "Mia Manager",
    "role": "manager",
    "assigned_farms": "UG Farm 001; UG Farm 002;UG Farm 003",
    "initial_password": "urbangreen",
}
OPERATOR = {
    "email": "operator@example.de",
    "full_name": "Otto Operator",
    "role": "operator",
    "assigned_farms": "UG Farm 002",
    "initial_password": "urbangreen",
}


class FakeSeedStore:
    def __init__(self):
        self.roles = {"admin": 1, "manager": 2, "operator": 3}
        self.farms = {"UG Farm 001": 1, "UG Farm 002": 2, "UG Farm 003": 3}
        self.users = {}

    def existing_emails(self):
        return set(self.users)

    def role_ids(self):
        return self.roles

    def farm_ids(self):
        return self.farms

    def add_users(self, users):
        for item in users:
            self.users[item["user"]["email"]] = item


def fast_hash(password):
    return f"hashed:{password}"


@pytest.fixture
def store() -> FakeSeedStore:
    return FakeSeedStore()


@pytest.fixture
def clock():
    ticks = itertools.count(100, 100)
    return lambda: next(ticks)


def seed(store, rows, clock, hasher=fast_hash):
    return seed_users(store, rows, clock=clock, hasher=hasher)


def test_users_get_their_role_and_assigned_farms(store, clock):
    created = seed(store, [ADMIN, MANAGER, OPERATOR], clock)

    farm_ids = {
        email: [p["farm_id"] for p in item["permissions"]]
        for email, item in store.users.items()
    }
    assert created == (3, 0)
    assert farm_ids[ADMIN["email"]] == [None]
    assert farm_ids[MANAGER["email"]] == [1, 2, 3]
    assert farm_ids[OPERATOR["email"]] == [2]
    assert {p["role_id"] for p in store.users[MANAGER["email"]]["permissions"]} == {2}


def test_the_password_is_only_stored_as_an_argon2_hash(store, clock):
    seed(store, [ADMIN], clock, hasher=hash_password)

    stored = store.users[ADMIN["email"]]["user"]["password_hash"]
    assert stored.startswith("$argon2id$")
    assert "urbangreen" not in stored
    assert verify_password("urbangreen", stored) is True


def test_every_row_gets_the_same_seed_time_and_stays_not_deleted(store, clock):
    seed(store, [ADMIN, MANAGER], clock)

    for item in store.users.values():
        stamped = [item["user"], *item["permissions"]]
        assert all(row["created_at"] == row["updated_at"] == 100 for row in stamped)
        assert all("is_deleted" not in row for row in stamped)


def test_running_it_again_changes_nothing_and_hashes_nothing(store, clock):
    hashed = []

    def counting_hash(password):
        hashed.append(password)
        return fast_hash(password)

    seed(store, [ADMIN, MANAGER], clock, hasher=counting_hash)
    before = dict(store.users)
    hashed.clear()

    again = seed(store, [ADMIN, MANAGER], clock, hasher=counting_hash)

    assert again == (0, 2)
    assert store.users == before
    assert hashed == []


def test_an_existing_user_is_left_and_new_ones_are_added(store, clock):
    store.users[ADMIN["email"]] = {"user": {"password_hash": "changed"}}

    created = seed(store, [ADMIN, OPERATOR], clock)

    assert created == (1, 1)
    assert store.users[ADMIN["email"]]["user"]["password_hash"] == "changed"
    assert OPERATOR["email"] in store.users


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"role": "boss"}, "Unknown role 'boss'"),
        ({"assigned_farms": "UG Farm 001;UG Farm 99"}, "Unknown farm 'UG Farm 99'"),
        ({"role": "operator", "assigned_farms": ""}, "without any farm"),
    ],
)
def test_a_row_that_does_not_match_the_database_stops_the_seed(
    store, clock, change, message
):
    with pytest.raises(SeedError, match=message):
        seed(store, [OPERATOR, {**MANAGER, **change}], clock)

    assert store.users == {}


def test_the_users_file_is_read_with_its_column_names(tmp_path):
    path = tmp_path / "users.csv"
    path.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "a@b.de,Ann Bee,manager,UG Farm 001;UG Farm 002,secret\n",
        encoding="utf-8",
    )

    assert read_users_file(path) == [
        {
            "email": "a@b.de",
            "full_name": "Ann Bee",
            "role": "manager",
            "assigned_farms": "UG Farm 001;UG Farm 002",
            "initial_password": "secret",
        }
    ]


def test_emails_are_stored_trimmed_and_lowercase(store, clock):
    seed(store, [{**ADMIN, "email": " Admin@UrbanGreen.de "}], clock)

    assert list(store.users) == ["admin@urbangreen.de"]
