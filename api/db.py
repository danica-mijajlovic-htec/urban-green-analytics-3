from functools import lru_cache

from sqlalchemy import create_engine, event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from api.config import get_settings
from api.data_access.models import CommonColumns


@lru_cache
def get_engine():
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def get_session():
    with Session(get_engine()) as session:
        yield session


@event.listens_for(Session, "do_orm_execute")
def hide_deleted_rows(state: ORMExecuteState) -> None:

    if state.is_select and not state.execution_options.get("include_deleted", False):
        state.statement = state.statement.options(
            with_loader_criteria(
                CommonColumns,
                lambda cls: cls.is_deleted.is_(False),
                include_aliases=True,
            )
        )
