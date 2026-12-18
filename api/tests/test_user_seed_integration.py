import csv
import os
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.data_access.auth import AuthRepository
from api.models import Farm, Role, User, UserPermission
from api.security import verify_password
from api.seed_users import run_seed
from api.services.user_seed import SeedDataError

INIT_DIR = Path(__file__).resolve().parents[2] / "services/postgres/db/init"

SCHEMA_SCRIPTS = (
    "01_create_lookup_tables.sql",
    "02_create_core_tables.sql",
    "03_create_user_tables.sql",
    "04_create_indexes.sql",
)

TEST_PASSWORD = "integration-test-password"


@pytest.fixture
def postgres_engine():
    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured.")

    url = make_url(database_url)

    if url.drivername != "postgresql+psycopg" or url.database != "urban_green_test":
        pytest.fail("A dedicated PostgreSQL test database is required.")

    schema = f"seed_test_{uuid4().hex}"

    engine = create_engine(
        url,
        connect_args={"options": f"-csearch_path={schema}"},
    )

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

            with connection.connection.driver_connection.cursor() as cursor:
                for script in SCHEMA_SCRIPTS:
                    cursor.execute((INIT_DIR / script).read_text(encoding="utf-8"))

                cursor.execute(
                    """
                    INSERT INTO roles
                        (name, description, created_at, updated_at)
                    VALUES
                        ('admin', 'Administrator', 1000, 1000),
                        ('manager', 'Manager', 1000, 1000),
                        ('operator', 'Operator', 1000, 1000);

                    INSERT INTO cities
                        (name, region, country, created_at, updated_at)
                    VALUES
                        ('Test City', 'Test Region', 'Serbia', 1000, 1000);

                    INSERT INTO infrastructure_types
                        (name, description, created_at, updated_at)
                    VALUES
                        ('Greenhouse', 'Test type', 1000, 1000);

                    INSERT INTO growing_system_types
                        (name, description, created_at, updated_at)
                    VALUES
                        ('Soil', 'Test system', 1000, 1000);

                    INSERT INTO farms (
                        name,
                        street_address,
                        city_id,
                        latitude,
                        longitude,
                        infrastructure_type_id,
                        growing_system_type_id,
                        floor_area_sq_m,
                        growing_beds,
                        created_at,
                        updated_at
                    )
                    SELECT
                        names.name,
                        'Test address',
                        cities.id,
                        44.0,
                        20.0,
                        infrastructure_types.id,
                        growing_system_types.id,
                        100,
                        10,
                        1000,
                        1000
                    FROM (
                        VALUES ('Farm A'), ('Farm B')
                    ) AS names(name)
                    CROSS JOIN cities
                    CROSS JOIN infrastructure_types
                    CROSS JOIN growing_system_types;
                    """
                )

        yield engine

    finally:
        try:
            with engine.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        finally:
            engine.dispose()


@pytest.fixture
def seed_csv(tmp_path):
    path = tmp_path / "users_export.csv"

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)

        writer.writerow(
            [
                "email",
                "full_name",
                "role",
                "assigned_farms",
                "initial_password",
            ]
        )

        writer.writerows(
            [
                [
                    "admin@example.com",
                    "Test Admin",
                    "admin",
                    "",
                    TEST_PASSWORD,
                ],
                [
                    "manager@example.com",
                    "Test Manager",
                    "manager",
                    "Farm A;Farm B",
                    TEST_PASSWORD,
                ],
                [
                    "operator@example.com",
                    "Test Operator",
                    "operator",
                    "Farm A",
                    TEST_PASSWORD,
                ],
            ]
        )

    return path


def test_seed_creates_users_and_permissions(postgres_engine, seed_csv):
    result = run_seed(seed_csv, postgres_engine)

    assert result.users_created == 3
    assert result.permissions_created == 4
    assert result.users_skipped == 0

    with Session(postgres_engine) as session:
        users = session.scalars(select(User)).all()
        permissions = session.scalars(select(UserPermission)).all()

        assert len(users) == 3
        assert len(permissions) == 4

        assert len({user.password_hash for user in users}) == 3

        for user in users:
            assert user.password_hash.startswith("$argon2id$")
            assert verify_password(TEST_PASSWORD, user.password_hash)
            assert user.created_at == user.updated_at
            assert user.created_at > 0
            assert user.is_deleted is False

        for permission in permissions:
            assert permission.created_at == permission.updated_at
            assert permission.created_at > 0
            assert permission.is_deleted is False

        assignments = session.execute(
            select(User.email, Role.name, Farm.name)
            .select_from(UserPermission)
            .join(User, User.id == UserPermission.user_id)
            .join(Role, Role.id == UserPermission.role_id)
            .outerjoin(Farm, Farm.id == UserPermission.farm_id)
        ).all()

        assert set(assignments) == {
            ("admin@example.com", "admin", None),
            ("manager@example.com", "manager", "Farm A"),
            ("manager@example.com", "manager", "Farm B"),
            ("operator@example.com", "operator", "Farm A"),
        }


def database_snapshot(engine):
    with Session(engine) as session:
        users = session.execute(
            select(User.__table__).order_by(User.__table__.c.id)
        ).all()

        permissions = session.execute(
            select(UserPermission.__table__).order_by(UserPermission.__table__.c.id)
        ).all()

        return users, permissions


def test_seed_is_idempotent(postgres_engine, seed_csv):
    run_seed(seed_csv, postgres_engine)

    before = database_snapshot(postgres_engine)

    result = run_seed(seed_csv, postgres_engine)

    after = database_snapshot(postgres_engine)

    assert result.users_created == 0
    assert result.permissions_created == 0
    assert result.users_skipped == 3

    assert before == after


def test_seed_rolls_back_when_database_insert_fails(postgres_engine, seed_csv):
    with postgres_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            ALTER TABLE user_permissions
            ADD CONSTRAINT test_admin_permissions_only
            CHECK (farm_id IS NULL)
            """
        )

    before = database_snapshot(postgres_engine)

    with pytest.raises(IntegrityError):
        run_seed(seed_csv, postgres_engine)

    after = database_snapshot(postgres_engine)

    assert before == after
    assert after == ([], [])


def test_seed_does_not_restore_deleted_users(postgres_engine, seed_csv):
    run_seed(seed_csv, postgres_engine)

    with postgres_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            UPDATE user_permissions
            SET is_deleted = true, updated_at = updated_at + 1
            WHERE user_id = (
                SELECT id FROM users
                WHERE email = 'operator@example.com'
            )
            """
        )

        connection.exec_driver_sql(
            """
            UPDATE users
            SET is_deleted = true, updated_at = updated_at + 1
            WHERE email = 'operator@example.com'
            """
        )

    before = database_snapshot(postgres_engine)

    result = run_seed(seed_csv, postgres_engine)

    after = database_snapshot(postgres_engine)

    assert result.users_created == 0
    assert result.permissions_created == 0
    assert result.users_skipped == 3

    assert before == after

    with Session(postgres_engine) as session:
        active_users = session.scalars(select(User)).all()

        assert len(active_users) == 2


@pytest.mark.parametrize(
    "delete_statement",
    [
        "UPDATE roles SET is_deleted = true WHERE name = 'manager'",
        "UPDATE farms SET is_deleted = true WHERE name = 'Farm A'",
    ],
    ids=["deleted-role", "deleted-farm"],
)
def test_seed_rejects_deleted_references(postgres_engine, seed_csv, delete_statement):
    with postgres_engine.begin() as connection:
        connection.exec_driver_sql(delete_statement)

    with pytest.raises(SeedDataError):
        run_seed(seed_csv, postgres_engine)

    assert database_snapshot(postgres_engine) == ([], [])


def test_auth_repository_finds_only_active_users(postgres_engine, seed_csv):
    run_seed(seed_csv, postgres_engine)

    with Session(postgres_engine) as session:
        repository = AuthRepository(session)

        user = repository.get_by_email("operator@example.com")

        assert user is not None

        user_id = user.id

        assert repository.get_by_id(user_id) is not None
        assert repository.get_by_email("missing@example.com") is None
        assert repository.get_by_id(999999) is None

        user.is_deleted = True

        session.commit()

    with Session(postgres_engine) as session:
        repository = AuthRepository(session)

        assert repository.get_by_email("operator@example.com") is None
        assert repository.get_by_id(user_id) is None
