from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from api.data_access.database_errors import database_operation
from api.errors import ApplicationError, ErrorCode


@pytest.mark.parametrize(
    ("sqlstate", "expected_code"),
    [
        ("23505", ErrorCode.DUPLICATE_RESOURCE),
        ("23503", ErrorCode.INVALID_REFERENCE),
        ("23514", ErrorCode.VALIDATION_ERROR),
    ],
)
def test_integrity_error_mapping(sqlstate, expected_code):
    session = Mock()

    original = Exception("Database constraint violation")
    original.sqlstate = sqlstate
    original.diag = SimpleNamespace(constraint_name="test_constraint")

    error = IntegrityError("INSERT", {}, original)

    with pytest.raises(ApplicationError) as exc:
        with database_operation(session):
            raise error

    assert exc.value.code == expected_code
    session.rollback.assert_called_once()


def test_database_unavailable():
    session = Mock()

    error = OperationalError(
        "SELECT 1",
        {},
        OSError("Connection refused"),
    )

    with pytest.raises(ApplicationError) as exc:
        with database_operation(session):
            raise error

    assert exc.value.code == ErrorCode.DATABASE_UNAVAILABLE
    session.rollback.assert_called_once()


def test_unexpected_error_is_not_hidden():
    session = Mock()

    with pytest.raises(RuntimeError, match="Unexpected failure"):
        with database_operation(session):
            raise RuntimeError("Unexpected failure")

    session.rollback.assert_called_once()


def test_successful_operation_does_not_roll_back():
    session = Mock()

    with database_operation(session):
        pass

    session.rollback.assert_not_called()
