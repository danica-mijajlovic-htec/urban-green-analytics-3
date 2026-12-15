from sqlalchemy import BigInteger, event
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    ORMExecuteState,
    Session,
    mapped_column,
    with_loader_criteria,
)


class Base(DeclarativeBase):
    type_annotation_map = {int: BigInteger}


class CommonColumns:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[int]
    updated_at: Mapped[int]
    is_deleted: Mapped[bool] = mapped_column(default=False)


# one global hook, so no query has to remember the is_deleted filter
@event.listens_for(Session, "do_orm_execute")
def hide_deleted_rows(state: ORMExecuteState) -> None:
    # lazy and column loads inherit the criteria from the original query
    if (
        state.is_select
        and not state.is_column_load
        and not state.is_relationship_load
        and not state.execution_options.get("include_deleted")
    ):
        state.statement = state.statement.options(
            with_loader_criteria(
                CommonColumns,
                lambda cls: cls.is_deleted.is_(False),
                include_aliases=True,
            )
        )
