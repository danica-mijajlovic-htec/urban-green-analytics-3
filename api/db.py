from functools import lru_cache

from sqlalchemy import create_engine, event
from sqlalchemy.orm import (
    ORMExecuteState,
    Session,
    with_loader_criteria,
)

from api.config import get_settings
from api.data_access.models.base import BaseModel


class OperationalSession(Session):
    """Session used to access operational database records."""


@event.listens_for(OperationalSession, "do_orm_execute")
def apply_soft_delete_filter(execute_state: ORMExecuteState) -> None:
    """Exclude soft-deleted records from ORM queries by default."""
    if (
        execute_state.is_select
        and execute_state.is_orm_statement
        and not execute_state.is_column_load
        and not execute_state.is_relationship_load
        and not execute_state.execution_options.get("include_deleted", False)
    ):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                BaseModel,
                lambda model: model.is_deleted.is_(False),
                include_aliases=True,
            )
        )


@lru_cache
def get_engine():
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


def get_session():
    with OperationalSession(get_engine()) as session:
        yield session
