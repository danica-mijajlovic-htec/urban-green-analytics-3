import logging

import pytest
from sqlalchemy import BigInteger, create_engine, func, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import api.seed
from api.models import Base, Farm, Role, User, UserPermission
from api.seed import SeedError, seed_users
from api.services.passwords import verify_password

PASSWORD = "urbangreen"
ROWS = [
    {
        "email": " Ada.Admin@Example.com ",
        "full_name": " Ada Admin ",
        "role": "admin",
        "assigned_farms": "",
        "initial_password": PASSWORD,
    },
    {
        "email": "mia.manager@example.com",
        "full_name": "Mia Manager",
        "role": "manager",
        "assigned_farms": "Farm 1;Farm 2",
        "initial_password": PASSWORD,
    },
    {
        "email": "otto.operator@example.com",
        "full_name": "Otto Operator",
        "role": "operator",
        "assigned_farms": "Farm 2",
        "initial_password": PASSWORD,
    },
]
TIMES = {"created_at": 1, "updated_at": 1, "is_deleted": False}


# SQLite only numbers new rows itself when the id column is INTEGER, not
# BIGINT. The seed lets the database pick ids, so the test tables use
# INTEGER. Postgres is unaffected.
@compiles(BigInteger, "sqlite")
def _bigint_as_integer(type_, compiler, **kw):
    return "INTEGER"


def farm(farm_id):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        **TIMES,
    )


def fill_lookups(session):
    session.add_all(
        [
            Role(id=1, name="admin", description="Admin.", **TIMES),
            Role(id=2, name="manager", description="Manager.", **TIMES),
            Role(id=3, name="operator", description="Operator.", **TIMES),
            farm(1),
            farm(2),
        ]
    )
    session.commit()


@pytest.fixture
def engine():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        fill_lookups(session)
        yield session


def permissions(session):
    """Every permission as (email, role id, farm id)."""
    rows = session.execute(
        select(User.email, UserPermission.role_id, UserPermission.farm_id)
        .join(UserPermission, UserPermission.user_id == User.id)
        .execution_options(include_deleted=True)
    )
    return {tuple(row) for row in rows}


def snapshot(session):
    users = session.execute(
        select(
            User.id, User.email, User.password_hash, User.created_at, User.updated_at
        )
        .order_by(User.id)
        .execution_options(include_deleted=True)
    ).all()
    perms = session.execute(
        select(UserPermission.id, UserPermission.updated_at)
        .order_by(UserPermission.id)
        .execution_options(include_deleted=True)
    ).all()
    return users, perms


def test_seed_adds_users_with_their_roles_and_farms(session):
    added = seed_users(session, ROWS, clock=lambda: 1000)

    assert added == (3, 4)
    assert permissions(session) == {
        ("ada.admin@example.com", 1, None),
        ("mia.manager@example.com", 2, 1),
        ("mia.manager@example.com", 2, 2),
        ("otto.operator@example.com", 3, 2),
    }
    admin = session.scalar(select(User).where(User.email == "ada.admin@example.com"))
    assert admin.full_name == "Ada Admin"


def test_passwords_are_stored_only_as_argon2_hashes(session):
    seed_users(session, ROWS, clock=lambda: 1000)

    hashes = session.scalars(select(User.password_hash)).all()

    assert all(h.startswith("$argon2id$") for h in hashes)
    assert PASSWORD not in hashes
    assert all(verify_password(PASSWORD, h) for h in hashes)
    # The same password gets a different salt, so a different hash.
    assert len(set(hashes)) == len(hashes)


def test_seeded_rows_get_timestamps_like_the_init_scripts(session):
    seed_users(session, ROWS, clock=lambda: 1000)

    for model in (User, UserPermission):
        rows = session.execute(
            select(model.created_at, model.updated_at, model.is_deleted)
        ).all()
        assert set(rows) == {(1000, 1000, False)}


def test_running_the_seed_again_changes_nothing(session):
    seed_users(session, ROWS, clock=lambda: 1000)
    before = snapshot(session)

    added = seed_users(session, ROWS, clock=lambda: 2000)

    assert added == (0, 0)
    assert snapshot(session) == before


def test_a_deleted_user_is_not_brought_back(session):
    seed_users(session, ROWS, clock=lambda: 1000)
    user = session.scalar(select(User).where(User.email == "mia.manager@example.com"))
    user.is_deleted = True
    session.commit()

    added = seed_users(session, ROWS, clock=lambda: 2000)

    assert added == (0, 0)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"assigned_farms": "Farm 1;Farm 99"}, "Unknown farm 'Farm 99'"),
        ({"role": "gardener"}, "Unknown role 'gardener'"),
        ({"assigned_farms": ""}, "has no assigned farms"),
        ({"role": "admin"}, "can't have assigned farms"),
    ],
)
def test_a_bad_row_stops_the_seed(session, change, message):
    rows = [*ROWS, {**ROWS[1], "email": "new@example.com", **change}]

    with pytest.raises(SeedError, match=message):
        seed_users(session, rows, clock=lambda: 1000)
    session.rollback()

    # Nothing was committed, not even the rows before the bad one.
    assert session.scalar(select(func.count(User.id))) == 0


def test_main_loads_the_csv_file(engine, tmp_path, monkeypatch, caplog):
    with Session(engine) as session:
        fill_lookups(session)
    csv_file = tmp_path / "users.csv"
    header = "email,full_name,role,assigned_farms,initial_password\n"
    lines = [
        f"{r['email'].strip()},{r['full_name'].strip()},{r['role']},"
        f"{r['assigned_farms']},{r['initial_password']}\n"
        for r in ROWS
    ]
    csv_file.write_text(header + "".join(lines), encoding="utf-8")
    monkeypatch.setenv("API_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("API_USERS_CSV", str(csv_file))
    monkeypatch.setattr(api.seed, "get_engine", lambda: engine)

    with caplog.at_level(logging.INFO):
        api.seed.main()

    assert "3 users and 4 permissions added" in caplog.text
    assert PASSWORD not in caplog.text
