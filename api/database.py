from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from api.config import get_settings


# cached so the whole process shares one connection pool
@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url, connect_args={"connect_timeout": 3}
    )


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
