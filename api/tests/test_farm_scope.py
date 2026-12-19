import pytest
from sqlalchemy import create_engine, func, literal, select

from api.data_access.scope import farm_scope_condition


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        (None, [1, 2, 3]),
        (frozenset({1, 3}), [1, 3]),
        (frozenset({2}), [2]),
        (frozenset(), []),
        (frozenset({999}), []),
    ],
)
def test_farm_scope_filters_rows_and_counts(scope, expected):
    engine = create_engine("sqlite+pysqlite:///:memory:")

    farms = (
        select(literal(1).label("farm_id"))
        .union_all(select(literal(2)), select(literal(3)))
        .subquery()
    )

    condition = farm_scope_condition(farms.c.farm_id, scope)

    try:
        with engine.connect() as connection:
            rows = connection.scalars(
                select(farms.c.farm_id).where(condition).order_by(farms.c.farm_id)
            ).all()

            total = connection.scalar(
                select(func.count()).select_from(farms).where(condition)
            )

        assert list(rows) == expected
        assert total == len(expected)

    finally:
        engine.dispose()
