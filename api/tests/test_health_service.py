import pytest

from api.services.health import HealthService
from api.tests.fakes import BrokenHealthRepository, WorkingHealthRepository


def test_database_is_up_when_ping_works():
    assert HealthService(WorkingHealthRepository()).is_database_up() is True


def test_database_is_down_when_ping_raises_a_database_error():
    assert HealthService(BrokenHealthRepository()).is_database_up() is False


# only database errors mean "down", don't hide code bugs
def test_other_errors_are_not_swallowed():
    class BuggyRepository:
        def ping(self) -> None:
            raise RuntimeError("bug")

    with pytest.raises(RuntimeError):
        HealthService(BuggyRepository()).is_database_up()
