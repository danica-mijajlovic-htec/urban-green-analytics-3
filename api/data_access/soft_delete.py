from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

from api.models import SoftDeleteMixin


@event.listens_for(Session, "do_orm_execute")
def filter_deleted_rows(execute_state):
    """Hide soft-deleted rows from ORM SELECT queries by default."""
    if (
        execute_state.is_select
        and not execute_state.is_column_load
        and not execute_state.is_relationship_load
        and not execute_state.execution_options.get("include_deleted", False)
    ):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                SoftDeleteMixin,
                lambda model: model.is_deleted.is_(False),
                include_aliases=True,
            )
        )
