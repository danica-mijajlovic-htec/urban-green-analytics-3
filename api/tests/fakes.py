from sqlalchemy.exc import OperationalError


class WorkingHealthRepository:
    def ping(self) -> None:
        pass


class BrokenHealthRepository:
    def ping(self) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))
