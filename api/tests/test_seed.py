import logging
from decimal import Decimal

import pytest
from pwdlib import PasswordHash
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from api import seed
from api.models import Base, Farm, Role, User, UserPermission
from api.seed import SeedError, SeedUser, read_users, seed_users

NOW = 1_797_000_000
PASSWORD = "urbangreen"
HASHER = PasswordHash.recommended()

USERS = [
    SeedUser("erika@example.com", "Erika Beckmann", "admin", (), PASSWORD),
    SeedUser(
        "max@example.com",
        "Max Müller",
        "manager",
        ("UG Farm 001", "UG Farm 002"),
        PASSWORD,
    ),
    SeedUser("lena@example.com", "Lena Groß", "operator", ("UG Farm 001",), PASSWORD),
]


def stamps(deleted: bool = False) -> dict:
    return {"created_at": 1, "updated_at": 1, "is_deleted": deleted}


def farm(farm_id: int, name: str, *, deleted: bool = False) -> Farm:
    return Farm(
        id=farm_id,
        name=name,
        street_address="1 Green Street",
        city_id=1,
        latitude=Decimal("44.8"),
        longitude=Decimal("20.4"),
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        **stamps(deleted),
    )


@pytest.fixture
def engine():
    # StaticPool keeps one in-memory database for every session.
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Role(id=1, name="admin", description="Admin.", **stamps()),
                Role(id=2, name="manager", description="Manager.", **stamps()),
                Role(id=3, name="operator", description="Operator.", **stamps()),
                farm(1, "UG Farm 001"),
                farm(2, "UG Farm 002"),
                farm(3, "UG Farm 003", deleted=True),
            ]
        )
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


def run(session: Session, users=USERS) -> tuple[int, int]:
    # One transaction, like main(): commit, or roll back on error.
    try:
        result = seed_users(session, users, password_hash=HASHER, now=NOW)
    except Exception:
        session.rollback()
        raise
    session.commit()
    return result


def count(session: Session, model) -> int:
    return session.scalar(
        select(func.count()).select_from(model).execution_options(include_deleted=True)
    )


def test_adds_every_user_with_their_role_and_farms(session):
    assert run(session) == (3, 0)

    rows = session.execute(
        select(User.email, Role.name, UserPermission.farm_id)
        .join(UserPermission, UserPermission.user_id == User.id)
        .join(Role, Role.id == UserPermission.role_id)
    ).all()
    assert sorted(rows) == [
        ("erika@example.com", "admin", None),
        ("lena@example.com", "operator", 1),
        ("max@example.com", "manager", 1),
        ("max@example.com", "manager", 2),
    ]


def test_passwords_are_stored_only_as_argon2_hashes(session):
    run(session)

    hashes = session.scalars(select(User.password_hash)).all()
    assert all(h.startswith("$argon2id$") for h in hashes)
    assert PASSWORD not in hashes
    assert len(set(hashes)) == 3
    assert all(HASHER.verify(PASSWORD, h) for h in hashes)


def test_rows_get_one_timestamp_and_are_not_deleted(session):
    run(session)

    for model in (User, UserPermission):
        rows = session.execute(
            select(model.created_at, model.updated_at, model.is_deleted)
        ).all()
        assert set(rows) == {(NOW, NOW, False)}


def test_running_again_changes_nothing(session):
    run(session)
    hashes = session.scalars(select(User.password_hash).order_by(User.id)).all()

    assert run(session) == (0, 3)
    assert count(session, User) == 3
    assert count(session, UserPermission) == 4
    assert session.scalars(select(User.password_hash).order_by(User.id)).all() == hashes


def test_a_deleted_user_is_not_brought_back(session):
    run(session)
    lena = session.scalars(select(User).where(User.email == "lena@example.com")).one()
    lena.is_deleted = True
    session.commit()

    assert run(session) == (0, 3)
    assert count(session, User) == 3


@pytest.mark.parametrize(
    ("bad_user", "problem"),
    [
        (
            SeedUser("x@example.com", "X", "operator", ("Nowhere",), PASSWORD),
            "unknown farm 'Nowhere'",
        ),
        (
            SeedUser("x@example.com", "X", "operator", ("UG Farm 003",), PASSWORD),
            "unknown farm 'UG Farm 003'",
        ),
        (
            SeedUser("x@example.com", "X", "boss", ("UG Farm 001",), PASSWORD),
            "unknown role 'boss'",
        ),
        (
            SeedUser("x@example.com", "X", "admin", ("UG Farm 001",), PASSWORD),
            "An admin cannot have a farm.",
        ),
        (
            SeedUser("x@example.com", "X", "manager", (), PASSWORD),
            "A manager or operator must have a farm.",
        ),
        (
            SeedUser("x@example.com", "X", "operator", (), PASSWORD),
            "A manager or operator must have a farm.",
        ),
        (
            SeedUser(
                "x@example.com",
                "X",
                "operator",
                ("UG Farm 001", "UG Farm 002"),
                PASSWORD,
            ),
            "An operator can have only one farm.",
        ),
        (
            SeedUser(
                "x@example.com",
                "X",
                "manager",
                ("UG Farm 001", "UG Farm 001"),
                PASSWORD,
            ),
            "A user can have only one role per farm.",
        ),
    ],
)
def test_a_bad_row_writes_nothing(session, bad_user, problem):
    with pytest.raises(SeedError) as error:
        run(session, [*USERS, bad_user])

    assert problem in str(error.value)
    assert count(session, User) == 0
    assert count(session, UserPermission) == 0


def test_read_users_splits_farms_and_keeps_the_password_out_of_repr(tmp_path):
    csv_file = tmp_path / "users.csv"
    csv_file.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "erika@example.com,Erika Beckmann,admin,,secret\n"
        "Max@Example.com,Max Müller,manager,UG Farm 001; UG Farm 002,secret\n",
        encoding="utf-8",
    )

    users = read_users(csv_file)

    assert users[0].farms == ()
    assert users[1].full_name == "Max Müller"
    assert users[1].farms == ("UG Farm 001", "UG Farm 002")
    assert users[1].email == "max@example.com"
    assert "secret" not in repr(users[1])


def test_main_seeds_and_reports_success(engine, tmp_path, monkeypatch, caplog):
    csv_file = tmp_path / "users.csv"
    csv_file.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "erika@example.com,Erika Beckmann,admin,,secret\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(seed, "CSV_PATH", csv_file)
    monkeypatch.setattr(seed, "get_engine", lambda: engine)
    caplog.set_level(logging.INFO, logger="api.seed")

    assert seed.main() == 0
    assert "Seeded 1 users, skipped 0" in caplog.text
    assert "secret" not in caplog.text


def test_main_fails_and_writes_nothing_on_a_bad_row(engine, tmp_path, monkeypatch):
    csv_file = tmp_path / "users.csv"
    csv_file.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "x@example.com,X,operator,Nowhere,secret\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(seed, "CSV_PATH", csv_file)
    monkeypatch.setattr(seed, "get_engine", lambda: engine)

    assert seed.main() == 1
    with Session(engine) as session:
        assert count(session, User) == 0
