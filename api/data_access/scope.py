from typing import Any

from sqlalchemy import ColumnElement

from api.authorization import FarmScope


def in_scope(column: Any, scope: FarmScope) -> list[ColumnElement[bool]]:
    """WHERE conditions that keep a query to the farms in `scope`.

    Every farm needs none. Otherwise the column must be one of the
    farms, and an empty scope matches nothing.
    """
    if scope.farm_ids is None:
        return []
    return [column.in_(scope.farm_ids)]
