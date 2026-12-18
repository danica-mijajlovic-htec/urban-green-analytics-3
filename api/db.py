from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.config import get_database_settings
from api.data_access.farm_scope import limit_to_farms


@lru_cache
def get_engine():
    return create_engine(
        get_database_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def get_session():
    with Session(get_engine()) as session:
        limit_to_farms(session)
        yield session
