from sqlalchemy import true
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

from api.authorization_types import FarmScope


def farm_scope_condition(
    column: InstrumentedAttribute[int] | ColumnElement[int],
    farm_scope: FarmScope,
) -> ColumnElement[bool]:
    """Build a SQL condition restricting rows to authorized farms."""

    if farm_scope is None:
        return true()

    return column.in_(farm_scope)
