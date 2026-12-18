import csv
from dataclasses import replace
from unittest.mock import Mock, call

import pytest

from api.data_access.user_seed import UserSeedRepository
from api.security import verify_password
from api.services.user_seed import (
    CSV_COLUMNS,
    SeedDataError,
    SeedResult,
    SeedUser,
    read_seed_users,
    seed_users,
)


def write_csv(tmp_path, rows, header=None):
    path = tmp_path / "users.csv"

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(CSV_COLUMNS if header is None else header)
        writer.writerows(rows)

    return path


def test_read_seed_users_accepts_all_roles(tmp_path):
    path = write_csv(
        tmp_path,
        [
            ["admin@example.com", "Admin User", "admin", "", "pass1"],
            [
                "operator@example.com",
                "Operator User",
                "operator",
                "UG Farm 001",
                "pass2",
            ],
            [
                "manager@example.com",
                "Manager User",
                "manager",
                "UG Farm 001;UG Farm 002",
                "pass3",
            ],
        ],
    )

    users = read_seed_users(path)

    assert len(users) == 3
    assert users[0].role == "admin"
    assert users[0].farm_names == ()
    assert users[1].farm_names == ("UG Farm 001",)
    assert users[2].farm_names == ("UG Farm 001", "UG Farm 002")


def test_read_seed_users_hides_password_from_repr(tmp_path):
    password = "unique-sensitive-test-password"

    path = write_csv(
        tmp_path,
        [["admin@example.com", "Admin User", "admin", "", password]],
    )

    user = read_seed_users(path)[0]

    assert user.initial_password == password
    assert password not in repr(user)
    assert "initial_password=" not in repr(user)
    assert repr(user) == repr(replace(user, initial_password="different-password"))


def test_read_seed_users_rejects_invalid_header(tmp_path):
    path = write_csv(
        tmp_path,
        [],
        header=["email", "password"],
    )

    with pytest.raises(SeedDataError, match="Invalid user CSV header"):
        read_seed_users(path)


@pytest.mark.parametrize(
    "row",
    [
        ["admin@example.com", "Admin User", "admin", ""],
        ["admin@example.com", "Admin User", "admin", "", "pass", "extra"],
    ],
)
def test_read_seed_users_rejects_invalid_row_structure(tmp_path, row):
    path = write_csv(tmp_path, [row])

    with pytest.raises(SeedDataError, match="Invalid CSV structure"):
        read_seed_users(path)


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        (0, "", "Invalid email"),
        (0, "a" * 255, "Invalid email"),
        (1, "", "Invalid full name"),
        (1, "a" * 151, "Invalid full name"),
        (4, "", "Missing password"),
        (4, "   ", "Missing password"),
        (2, "unknown", "Invalid role"),
    ],
)
def test_read_seed_users_rejects_invalid_fields(tmp_path, column, value, message):
    row = [
        "admin@example.com",
        "Admin User",
        "admin",
        "",
        "test-password",
    ]

    row[column] = value
    path = write_csv(tmp_path, [row])

    with pytest.raises(SeedDataError, match=message):
        read_seed_users(path)


@pytest.mark.parametrize(
    ("role", "assigned_farms", "message"),
    [
        ("manager", "UG Farm 001;", "Invalid farm name"),
        ("manager", "UG Farm 001;UG Farm 001", "Duplicate farm"),
        ("admin", "UG Farm 001", "Admin has assigned farms"),
        ("operator", "", "Operator requires one farm"),
        (
            "operator",
            "UG Farm 001;UG Farm 002",
            "Operator requires one farm",
        ),
        ("manager", "", "Manager requires farms"),
    ],
)
def test_read_seed_users_rejects_invalid_farm_assignments(
    tmp_path, role, assigned_farms, message
):
    path = write_csv(
        tmp_path,
        [
            [
                "user@example.com",
                "Test User",
                role,
                assigned_farms,
                "test-password",
            ],
        ],
    )

    with pytest.raises(SeedDataError, match=message):
        read_seed_users(path)


def test_read_seed_users_rejects_duplicate_email(tmp_path):
    path = write_csv(
        tmp_path,
        [
            ["user@example.com", "First User", "admin", "", "pass1"],
            ["user@example.com", "Second User", "admin", "", "pass2"],
        ],
    )

    with pytest.raises(SeedDataError, match="Duplicate email"):
        read_seed_users(path)


def test_read_seed_users_rejects_empty_csv(tmp_path):
    path = write_csv(tmp_path, [])

    with pytest.raises(SeedDataError, match="User CSV contains no users"):
        read_seed_users(path)


def test_read_seed_users_rejects_malformed_csv(tmp_path):
    path = tmp_path / "users.csv"

    path.write_text(
        ",".join(CSV_COLUMNS) + '\n"unterminated field',
        encoding="utf-8",
    )

    with pytest.raises(csv.Error):
        read_seed_users(path)


def test_read_seed_users_preserves_password_whitespace(tmp_path):
    password = "  test-password  "

    path = write_csv(
        tmp_path,
        [["admin@example.com", "Admin User", "admin", "", password]],
    )

    user = read_seed_users(path)[0]

    assert user.initial_password == password


@pytest.fixture
def seed_records():
    return [
        SeedUser(
            email="admin@example.com",
            full_name="Admin User",
            role="admin",
            farm_names=(),
            initial_password="test-only-password",
        ),
        SeedUser(
            email="operator@example.com",
            full_name="Operator User",
            role="operator",
            farm_names=("UG Farm 001",),
            initial_password="test-only-password",
        ),
        SeedUser(
            email="manager@example.com",
            full_name="Manager User",
            role="manager",
            farm_names=("UG Farm 001", "UG Farm 002"),
            initial_password="test-only-password",
        ),
    ]


@pytest.fixture
def seed_repository():
    repository = Mock(spec=UserSeedRepository)

    repository.get_existing_emails.return_value = set()

    repository.get_roles.return_value = {
        "admin": 1,
        "operator": 2,
        "manager": 3,
    }

    repository.get_farms.return_value = [
        ("UG Farm 001", 10),
        ("UG Farm 002", 20),
    ]

    repository.create_user.side_effect = [101, 102, 103]

    return repository


def test_seed_users_creates_users_and_permissions(
    seed_repository, seed_records, monkeypatch
):
    monkeypatch.setattr(
        "api.services.user_seed.now_epoch",
        lambda: 1234,
    )

    result = seed_users(seed_repository, seed_records)

    assert result == SeedResult(
        users_created=3,
        permissions_created=4,
        users_skipped=0,
    )

    assert seed_repository.create_user.call_count == 3

    hashes = set()

    for record, user_call in zip(
        seed_records,
        seed_repository.create_user.call_args_list,
        strict=True,
    ):
        values = user_call.kwargs

        assert values["email"] == record.email
        assert values["full_name"] == record.full_name
        assert values["timestamp"] == 1234

        password_hash = values["password_hash"]

        assert password_hash.startswith("$argon2id$")
        assert password_hash != record.initial_password
        assert verify_password(
            record.initial_password,
            password_hash,
        )

        hashes.add(password_hash)

    assert len(hashes) == 3

    assert seed_repository.create_permission.call_args_list == [
        call(
            user_id=101,
            role_id=1,
            farm_id=None,
            timestamp=1234,
        ),
        call(
            user_id=102,
            role_id=2,
            farm_id=10,
            timestamp=1234,
        ),
        call(
            user_id=103,
            role_id=3,
            farm_id=10,
            timestamp=1234,
        ),
        call(
            user_id=103,
            role_id=3,
            farm_id=20,
            timestamp=1234,
        ),
    ]


def test_seed_users_skips_all_existing_users(
    seed_repository, seed_records, monkeypatch
):
    seed_repository.get_existing_emails.return_value = {
        user.email for user in seed_records
    }

    hasher = Mock()
    monkeypatch.setattr(
        "api.services.user_seed.hash_password",
        hasher,
    )

    result = seed_users(seed_repository, seed_records)

    assert result == SeedResult(
        users_created=0,
        permissions_created=0,
        users_skipped=3,
    )

    hasher.assert_not_called()
    seed_repository.create_user.assert_not_called()
    seed_repository.create_permission.assert_not_called()
    seed_repository.get_roles.assert_not_called()
    seed_repository.get_farms.assert_not_called()


def test_seed_users_creates_only_missing_users(seed_repository, seed_records):
    seed_repository.get_existing_emails.return_value = {
        "admin@example.com",
        "manager@example.com",
    }

    result = seed_users(seed_repository, seed_records)

    assert result == SeedResult(
        users_created=1,
        permissions_created=1,
        users_skipped=2,
    )

    seed_repository.create_user.assert_called_once()

    assert (
        seed_repository.create_user.call_args.kwargs["email"] == "operator@example.com"
    )

    seed_repository.create_permission.assert_called_once()

    permission = seed_repository.create_permission.call_args.kwargs

    assert permission["farm_id"] == 10
    assert permission["role_id"] == 2


def test_seed_users_rejects_missing_role(seed_repository, seed_records):
    seed_repository.get_roles.return_value = {
        "admin": 1,
        "operator": 2,
    }

    with pytest.raises(
        SeedDataError,
        match="Required active role does not exist",
    ):
        seed_users(seed_repository, seed_records)

    seed_repository.create_user.assert_not_called()
    seed_repository.create_permission.assert_not_called()


def test_seed_users_rejects_missing_farm(seed_repository, seed_records):
    seed_repository.get_farms.return_value = [
        ("UG Farm 001", 10),
    ]

    with pytest.raises(
        SeedDataError,
        match="Assigned farm is missing or ambiguous",
    ):
        seed_users(seed_repository, seed_records)

    seed_repository.create_user.assert_not_called()
    seed_repository.create_permission.assert_not_called()


def test_seed_users_rejects_ambiguous_farm_name(seed_repository, seed_records):
    seed_repository.get_farms.return_value = [
        ("UG Farm 001", 10),
        ("UG Farm 002", 20),
        ("UG Farm 002", 30),
    ]

    with pytest.raises(
        SeedDataError,
        match="Assigned farm is missing or ambiguous",
    ):
        seed_users(seed_repository, seed_records)

    seed_repository.create_user.assert_not_called()
    seed_repository.create_permission.assert_not_called()


def test_seed_email_case_and_whitespace_are_normalized(tmp_path):
    path = tmp_path / "users.csv"
    path.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        " Admin@Example.COM ,Test Admin,admin,,test-password\n",
        encoding="utf-8",
    )

    users = read_seed_users(path)

    assert users[0].email == "admin@example.com"


def test_seed_rejects_duplicates_after_email_normalization(tmp_path):
    path = tmp_path / "users.csv"
    path.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "admin@example.com,First Admin,admin,,test-password\n"
        " Admin@Example.COM ,Second Admin,admin,,test-password\n",
        encoding="utf-8",
    )

    with pytest.raises(SeedDataError, match="Duplicate email at line 3"):
        read_seed_users(path)
