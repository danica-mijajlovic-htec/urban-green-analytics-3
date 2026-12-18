from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import seed_users as seed_command
from api.services.user_seed import SeedDataError, SeedResult


def test_main_reports_success(monkeypatch, capsys, tmp_path):
    csv_path = tmp_path / "users.csv"
    engine = Mock(spec=Engine)

    run_seed = Mock(
        return_value=SeedResult(
            users_created=84,
            permissions_created=152,
            users_skipped=0,
        )
    )

    monkeypatch.setattr(seed_command, "get_engine", lambda: engine)
    monkeypatch.setattr(seed_command, "run_seed", run_seed)

    exit_code = seed_command.main(["--csv", str(csv_path)])

    assert exit_code == 0

    run_seed.assert_called_once_with(csv_path, engine)

    captured = capsys.readouterr()

    assert "84 users created" in captured.out
    assert "152 permissions created" in captured.out
    assert "0 users skipped" in captured.out
    assert captured.err == ""


def test_main_uses_default_csv_path(monkeypatch):
    engine = Mock(spec=Engine)

    run_seed = Mock(
        return_value=SeedResult(
            users_created=0,
            permissions_created=0,
            users_skipped=84,
        )
    )

    monkeypatch.setattr(seed_command, "get_engine", lambda: engine)
    monkeypatch.setattr(seed_command, "run_seed", run_seed)

    assert seed_command.main([]) == 0

    run_seed.assert_called_once_with(
        Path("data/users_export.csv"),
        engine,
    )


def test_main_reports_failure_without_sensitive_details(monkeypatch, capsys):
    sensitive_value = "sensitive-test-value"

    run_seed = Mock(side_effect=RuntimeError(sensitive_value))

    monkeypatch.setattr(
        seed_command,
        "get_engine",
        lambda: Mock(spec=Engine),
    )

    monkeypatch.setattr(seed_command, "run_seed", run_seed)

    exit_code = seed_command.main([])

    assert exit_code == 1

    captured = capsys.readouterr()

    assert "User seeding failed" in captured.err
    assert "RuntimeError" in captured.err
    assert sensitive_value not in captured.err
    assert sensitive_value not in captured.out


def test_main_reports_database_configuration_failure(monkeypatch, capsys):
    get_engine = Mock(side_effect=RuntimeError("sensitive-database-value"))

    run_seed = Mock()

    monkeypatch.setattr(seed_command, "get_engine", get_engine)
    monkeypatch.setattr(seed_command, "run_seed", run_seed)

    assert seed_command.main([]) == 1

    run_seed.assert_not_called()

    captured = capsys.readouterr()

    assert "User seeding failed" in captured.err
    assert "sensitive-database-value" not in captured.err


def test_run_seed_rejects_invalid_csv_before_database_access(monkeypatch, tmp_path):
    path = tmp_path / "users.csv"

    path.write_text(
        "invalid,header\n",
        encoding="utf-8",
    )

    session = Mock()

    monkeypatch.setattr(seed_command, "Session", session)

    with pytest.raises(SeedDataError):
        seed_command.run_seed(path, Mock(spec=Engine))

    session.assert_not_called()


def test_main_help(capsys):
    with pytest.raises(SystemExit) as exc_info:
        seed_command.main(["--help"])

    assert exc_info.value.code == 0

    captured = capsys.readouterr()

    assert "--csv" in captured.out
    assert "Seed operational API users" in captured.out


@pytest.mark.parametrize(
    "message",
    [
        "Invalid role at line 12.",
        "Assigned farm is missing or ambiguous.",
    ],
)
def test_main_reports_seed_validation_error(monkeypatch, capsys, message):
    monkeypatch.setattr(seed_command, "get_engine", lambda: Mock(spec=Engine))
    monkeypatch.setattr(
        seed_command,
        "run_seed",
        Mock(side_effect=SeedDataError(message)),
    )

    assert seed_command.main([]) == 1

    captured = capsys.readouterr()

    assert message in captured.err


def test_run_seed_uses_transaction(monkeypatch, tmp_path):
    path = tmp_path / "users.csv"

    path.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "admin@example.com,Test Admin,admin,,test-password\n",
        encoding="utf-8",
    )

    session = MagicMock(spec=Session)
    session.__enter__.return_value = session

    repository = Mock()

    seed = Mock(return_value=SeedResult(1, 1, 0))

    monkeypatch.setattr(seed_command, "Session", Mock(return_value=session))
    monkeypatch.setattr(
        seed_command, "UserSeedRepository", Mock(return_value=repository)
    )
    monkeypatch.setattr(seed_command, "seed_users", seed)

    result = seed_command.run_seed(path, Mock(spec=Engine))

    assert result == SeedResult(1, 1, 0)

    session.begin.assert_called_once_with()
    repository.acquire_seed_lock.assert_called_once_with()

    seed.assert_called_once()
    session.begin.return_value.__exit__.assert_called_once_with(None, None, None)


def test_run_seed_propagates_database_error(monkeypatch, tmp_path):
    path = tmp_path / "users.csv"

    path.write_text(
        "email,full_name,role,assigned_farms,initial_password\n"
        "admin@example.com,Test Admin,admin,,test-password\n",
        encoding="utf-8",
    )

    session = MagicMock(spec=Session)
    session.__enter__.return_value = session

    error = IntegrityError("INSERT", {}, RuntimeError("test failure"))

    monkeypatch.setattr(seed_command, "Session", Mock(return_value=session))
    monkeypatch.setattr(seed_command, "UserSeedRepository", Mock())
    monkeypatch.setattr(seed_command, "seed_users", Mock(side_effect=error))

    with pytest.raises(IntegrityError):
        seed_command.run_seed(path, Mock(spec=Engine))

    exit_args = session.begin.return_value.__exit__.call_args.args

    assert exit_args[0] is IntegrityError
    assert exit_args[1] is error


def test_main_reports_database_error_without_sensitive_details(monkeypatch, capsys):
    error = IntegrityError(
        "INSERT",
        {"password_hash": "sensitive-value"},
        RuntimeError("database error"),
    )

    monkeypatch.setattr(seed_command, "get_engine", lambda: Mock(spec=Engine))
    monkeypatch.setattr(seed_command, "run_seed", Mock(side_effect=error))

    assert seed_command.main([]) == 1

    captured = capsys.readouterr()

    assert "database operation failed" in captured.err
    assert "IntegrityError" in captured.err
    assert "sensitive-value" not in captured.err
