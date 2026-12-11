"""Fixtures shared by all tests."""

from api.exceptions import DatabaseUnavailableError


class FakeHealthRepository:
    """Stands in for the real data-access layer in unit tests."""

    def __init__(self, *, database_up: bool = True) -> None:
        self.database_up = database_up
        self.ping_calls = 0

    def ping(self) -> None:
        self.ping_calls += 1
        if not self.database_up:
            raise DatabaseUnavailableError
