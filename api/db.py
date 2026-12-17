from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from api.config import DatabaseSettings


@lru_cache
def get_engine():
    return create_engine(
        DatabaseSettings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def get_session():
    with Session(get_engine()) as session:
        yield session
