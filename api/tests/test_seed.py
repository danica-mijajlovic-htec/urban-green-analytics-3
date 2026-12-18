import copy
import csv
import logging
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from api import seed
from api.config import SeedSettings
from api.data_access.users import UserSeedRepository
from api.security import verify_password
from api.services.seed import (
    SeedError,
    SeedResult,
    SeedUser,
    parse_users,
    read_users_csv,
    seed_users,
)
from api.tests.fake_user_seed_store import FakeUserSeedStore

NOW = 1_700_000_000
HEADER = "email,full_name,role,assigned_farms,initial_password"
DATABASE_URL = "postgresql+psycopg://test:test@localhost/test"
USERS_CSV = Path(__file__).resolve().parents[2] / "data" / "users_export.csv"


def fake_hash(password: str) -> str:
    return f"hash-of-{password}"


def rows(*lines: str) -> list[dict[str, str]]:
    return list(csv.DictReader([HEADER, *lines]))


def write_csv(folder: Path, *lines: str) -> Path:
    path = folder / "users.csv"
    path.write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8")
    return path


def user(
    line: int = 2,
    email: str = "a@x.de",
    role: str = "admin",
    farms: tuple[str, ...] | list[str] = (),
    password: str = "pw",
) -> SeedUser:
    return SeedUser(
        line=line,
        email=email,
        full_name="Some Name",
        role=role,
        farms=tuple(farms),
        password=password,
    )


# ----- parsing -----


def test_parse_reads_roles_farms_and_line_numbers():
    users = parse_users(
        rows(
            "a@x.de,Anna,admin,,pw1",
            "m@x.de,Max,manager,Farm 1;Farm 2,pw2",
            "o@x.de,Olga,operator,Farm 3,pw3",
        )
    )

    assert [(u.line, u.email, u.role, u.farms) for u in users] == [
        (2, "a@x.de", "admin", ()),
        (3, "m@x.de", "manager", ("Farm 1", "Farm 2")),
        (4, "o@x.de", "operator", ("Farm 3",)),
    ]
    assert users[1].password == "pw2"


def test_parse_cleans_up_values_but_keeps_the_password_as_is():
    [parsed] = parse_users(
        rows("  Mixed@X.de , Max ,manager, Farm 1 ; ;Farm 2;Farm 1 , pw ")
    )

    assert parsed.email == "mixed@x.de"
    assert parsed.full_name == "Max"
    assert parsed.farms == ("Farm 1", "Farm 2")
    assert parsed.password == " pw "


def test_parse_hides_the_password_from_repr():
    [parsed] = parse_users(rows("a@x.de,Anna,admin,,super-secret"))

    assert "super-secret" not in repr(parsed)


INVALID_ROWS = {
    "no email": ",Anna,admin,,pw",
    "email without at sign": "anna.x.de,Anna,admin,,pw",
    "email too long": f"{'a' * 250}@x.de,Anna,admin,,pw",
    "no name": "a@x.de,,admin,,pw",
    "name too long": f"a@x.de,{'n' * 151},admin,,pw",
    "no role": "a@x.de,Anna,,,pw",
    "no password": "a@x.de,Anna,admin,,",
    "short row": "a@x.de,Anna",
    "admin with a farm": "a@x.de,Anna,admin,Farm 1,pw",
    "operator without a farm": "a@x.de,Anna,operator,,pw",
    "operator with two farms": "a@x.de,Anna,operator,Farm 1;Farm 2,pw",
    "manager without a farm": "a@x.de,Anna,manager,,pw",
}


@pytest.mark.parametrize("line", INVALID_ROWS.values(), ids=INVALID_ROWS.keys())
def test_parse_rejects_an_invalid_row(line):
    with pytest.raises(SeedError, match="Line 2"):
        parse_users(rows(line))


def test_parse_rejects_a_repeated_email_whatever_its_case():
    with pytest.raises(SeedError, match="Line 3"):
        parse_users(rows("a@x.de,Anna,admin,,pw", "A@x.de,Ann,admin,,pw"))


def test_read_handles_a_byte_order_mark(tmp_path):
    path = tmp_path / "users.csv"
    path.write_text(f"{HEADER}\na@x.de,Anna,admin,,pw\n", encoding="utf-8-sig")

    assert [u.email for u in read_users_csv(path)] == ["a@x.de"]


def test_read_rejects_missing_columns(tmp_path):
    path = tmp_path / "users.csv"
    path.write_text("email,full_name\na@x.de,Anna\n", encoding="utf-8")

    with pytest.raises(SeedError, match="no column"):
        read_users_csv(path)


def test_read_reports_a_missing_file(tmp_path):
    with pytest.raises(SeedError, match="Can't read"):
        read_users_csv(tmp_path / "nope.csv")


def test_the_real_export_is_valid():
    users = read_users_csv(USERS_CSV)

    with USERS_CSV.open(encoding="utf-8", newline="") as source:
        expected = len(list(csv.DictReader(source)))
    assert len(users) == expected > 0
    assert {u.role for u in users} <= {"admin", "manager", "operator"}


# ----- seeding -----


def test_seed_creates_users_with_roles_farms_and_times():
    store = FakeUserSeedStore()
    users = [
        user(2, "a@x.de", "admin"),
        user(3, "m@x.de", "manager", ["Farm 1", "Farm 2"]),
        user(4, "o@x.de", "operator", ["Farm 3"]),
    ]

    result = seed_users(store, users, clock=lambda: NOW, hasher=fake_hash)

    assert result == SeedResult(created=3, skipped=0)
    assert [u["email"] for u in store.users.values()] == [
        "a@x.de",
        "m@x.de",
        "o@x.de",
    ]
    permissions = [
        (p["user_id"], p["role_id"], p["farm_id"]) for p in store.permissions
    ]
    assert permissions == [(1, 1, None), (2, 2, 1), (2, 2, 2), (3, 3, 3)]
    for row in [*store.users.values(), *store.permissions]:
        assert row["created_at"] == row["updated_at"] == NOW
    assert store.commits == 1


def test_passwords_are_stored_only_as_argon2_hashes():
    store = FakeUserSeedStore()

    seed_users(store, [user(password="urbangreen")])

    password_hash = store.users[1]["password_hash"]
    assert password_hash.startswith("$argon2id$")
    assert verify_password("urbangreen", password_hash)
    assert "urbangreen" not in str(store.users) + str(store.permissions)


def test_running_again_changes_nothing_and_hashes_nothing():
    store = FakeUserSeedStore()
    users = [
        user(2, "a@x.de", "admin"),
        user(3, "m@x.de", "manager", ["Farm 1", "Farm 2"]),
    ]
    seed_users(store, users, clock=lambda: NOW, hasher=fake_hash)
    before = copy.deepcopy((store.users, store.permissions))
    hashed: list[str] = []

    def spy(password: str) -> str:
        hashed.append(password)
        return fake_hash(password)

    result = seed_users(store, users, clock=lambda: NOW + 99, hasher=spy)

    assert result == SeedResult(created=0, skipped=2)
    assert (store.users, store.permissions) == before
    assert hashed == []


def test_an_existing_user_is_left_alone_even_when_deleted():
    store = FakeUserSeedStore()
    store.users[1] = {
        "id": 1,
        "email": "a@x.de",
        "password_hash": "keep-me",
        "is_deleted": True,
    }
    users = [user(2, "a@x.de", "admin"), user(3, "b@x.de", "admin")]

    result = seed_users(store, users, hasher=fake_hash)

    assert result == SeedResult(created=1, skipped=1)
    assert store.users[1]["password_hash"] == "keep-me"
    assert [u["email"] for u in store.users.values()] == ["a@x.de", "b@x.de"]
    assert [p["user_id"] for p in store.permissions] == [2]


def test_seed_takes_the_lock_before_reading_anything():
    store = FakeUserSeedStore()

    seed_users(store, [user()], hasher=fake_hash)

    assert store.calls[:2] == ["lock", "existing"]


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        (user(3, "o@x.de", "operator", ["Nowhere"]), "Line 3.*Nowhere"),
        (user(3, "j@x.de", "janitor", ["Farm 1"]), "Line 3.*janitor"),
    ],
    ids=["unknown farm", "unknown role"],
)
def test_seed_writes_nothing_when_a_row_cannot_be_resolved(bad, message):
    store = FakeUserSeedStore()

    with pytest.raises(SeedError, match=message):
        seed_users(store, [user(2, "a@x.de"), bad], hasher=fake_hash)

    assert store.users == {}
    assert store.permissions == []
    assert store.commits == 0


# ----- command -----


def test_run_seeds_and_reports_the_counts(tmp_path, caplog):
    path = write_csv(
        tmp_path,
        "a@x.de,Anna,admin,,urbangreen",
        "o@x.de,Olga,operator,Farm 1,urbangreen",
    )
    store = FakeUserSeedStore()

    with caplog.at_level(logging.INFO, logger="api.seed"):
        code = seed.run(store, path)

    assert code == 0
    assert len(store.users) == 2
    assert "created 2, skipped 0" in caplog.text
    assert "urbangreen" not in caplog.text


def test_run_fails_with_a_message_that_has_no_password(tmp_path, caplog):
    path = write_csv(tmp_path, "o@x.de,Olga,operator,Nowhere,urbangreen")
    store = FakeUserSeedStore()

    with caplog.at_level(logging.INFO, logger="api.seed"):
        code = seed.run(store, path)

    assert code == 1
    assert "Nowhere" in caplog.text
    assert "urbangreen" not in caplog.text
    assert store.users == {}


def test_run_fails_when_the_file_is_missing(tmp_path):
    assert seed.run(FakeUserSeedStore(), tmp_path / "nope.csv") == 1


def test_main_skips_everything_when_seeding_is_disabled(monkeypatch, caplog):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.delenv("API_SEED_USERS", raising=False)
    monkeypatch.setattr(seed, "get_seed_settings", lambda: SeedSettings())
    monkeypatch.setattr(
        seed, "get_engine", lambda: pytest.fail("must not touch the database")
    )

    with caplog.at_level(logging.INFO, logger="api.seed"):
        assert seed.main() == 0

    assert "disabled" in caplog.text


def test_main_seeds_through_the_repository_without_token_settings(
    monkeypatch,
):
    monkeypatch.setenv("API_DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("API_SEED_USERS", "true")
    monkeypatch.setenv("API_USERS_CSV_PATH", "/somewhere/users.csv")
    monkeypatch.delenv("API_JWT_SECRET")
    monkeypatch.delenv("API_JWT_EXPIRE_MINUTES")
    monkeypatch.setattr(seed, "get_seed_settings", lambda: SeedSettings())
    monkeypatch.setattr(seed, "get_engine", lambda: create_engine("sqlite://"))
    calls = []

    def fake_run(store, csv_path):
        calls.append((store, csv_path))
        return 0

    monkeypatch.setattr(seed, "run", fake_run)

    assert seed.main() == 0

    [(store, csv_path)] = calls
    assert isinstance(store, UserSeedRepository)
    assert csv_path == Path("/somewhere/users.csv")
