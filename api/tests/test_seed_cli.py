from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Engine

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
