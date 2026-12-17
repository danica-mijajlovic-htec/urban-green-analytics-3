from decimal import Decimal
from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from api.data_access.harvests import HarvestRepository
from api.models import Harvest


@pytest.fixture
def session():
    session = Mock(spec=Session)
    session.scalar.return_value = 0
    session.scalars.return_value.all.return_value = []
    return session


@pytest.fixture
def repository(session):
    return HarvestRepository(session)


def compile_sql(statement):
    return " ".join(
        str(
            statement.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        ).split()
    )


def where_conditions(sql):
    where = sql.split(" WHERE ", 1)[1]
    where = where.split(" ORDER BY ", 1)[0]
    where = where.split(" LIMIT ", 1)[0]
    return set(where.split(" AND "))


def list_statements(session):
    session.scalar.assert_called_once()
    session.scalars.assert_called_once()

    count_statement = session.scalar.call_args.args[0]
    list_statement = session.scalars.call_args.args[0]

    return compile_sql(count_statement), compile_sql(list_statement)


def assert_filters(session, expected):
    count_sql, list_sql = list_statements(session)

    expected = {
        "harvests.is_deleted IS false",
        *expected,
    }

    assert where_conditions(count_sql) == expected
    assert where_conditions(list_sql) == expected

    assert "count(harvests.id)" in count_sql
    assert " ORDER BY " not in count_sql
    assert " LIMIT " not in count_sql
    assert " OFFSET " not in count_sql


def test_default_list_query(repository, session):
    repository.list_harvests(limit=50, offset=0)

    assert_filters(session, set())

    _, list_sql = list_statements(session)

    assert "ORDER BY harvests.harvested_at DESC, harvests.id DESC" in list_sql
    assert list_sql.endswith("LIMIT 50 OFFSET 0")


@pytest.mark.parametrize(
    ("field", "value", "condition"),
    [
        ("farm_id", 35, "harvests.farm_id = 35"),
        ("crop_id", 2, "harvests.crop_id = 2"),
        (
            "quality_grade_id",
            3,
            "harvests.quality_grade_id = 3",
        ),
        (
            "harvested_from",
            100,
            "harvests.harvested_at >= 100",
        ),
        (
            "harvested_to",
            200,
            "harvests.harvested_at <= 200",
        ),
    ],
)
def test_individual_filters(repository, session, field, value, condition):
    repository.list_harvests(
        limit=50,
        offset=0,
        **{field: value},
    )

    assert_filters(session, {condition})


def test_combined_filters_and_inclusive_range(repository, session):
    repository.list_harvests(
        limit=50,
        offset=0,
        farm_id=35,
        crop_id=2,
        quality_grade_id=3,
        harvested_from=100,
        harvested_to=200,
    )

    assert_filters(
        session,
        {
            "harvests.farm_id = 35",
            "harvests.crop_id = 2",
            "harvests.quality_grade_id = 3",
            "harvests.harvested_at >= 100",
            "harvests.harvested_at <= 200",
        },
    )


@pytest.mark.parametrize(
    "sort_by",
    ["id", "harvested_at", "created_at", "weight_kg"],
)
@pytest.mark.parametrize("sort_order", ["asc", "desc"])
def test_sorting(repository, session, sort_by, sort_order):
    repository.list_harvests(
        limit=50,
        offset=0,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    _, list_sql = list_statements(session)

    direction = sort_order.upper()
    expected = f"harvests.{sort_by} {direction}"

    if sort_by != "id":
        expected += f", harvests.id {direction}"

    actual = list_sql.split(" ORDER BY ", 1)[1]
    actual = actual.split(" LIMIT ", 1)[0]

    assert actual == expected


def test_filtered_pagination(repository, session):
    repository.list_harvests(
        limit=10,
        offset=20,
        farm_id=35,
    )

    assert_filters(session, {"harvests.farm_id = 35"})

    _, list_sql = list_statements(session)

    assert list_sql.endswith("LIMIT 10 OFFSET 20")


def test_list_returns_rows_and_total(repository, session):
    harvest = Harvest(id=1)

    session.scalar.return_value = 523
    session.scalars.return_value.all.return_value = [harvest]

    rows, total = repository.list_harvests(limit=1, offset=0)

    assert rows == [harvest]
    assert total == 523


@pytest.mark.parametrize("count", [0, None])
def test_empty_list(repository, session, count):
    session.scalar.return_value = count

    rows, total = repository.list_harvests(limit=50, offset=0)

    assert rows == []
    assert total == 0


def test_offset_beyond_results_preserves_total(repository, session):
    session.scalar.return_value = 7

    rows, total = repository.list_harvests(limit=10, offset=100)

    assert rows == []
    assert total == 7

    _, list_sql = list_statements(session)

    assert list_sql.endswith("LIMIT 10 OFFSET 100")


def test_get_excludes_deleted_harvests(repository, session):
    session.scalar.return_value = None

    assert repository.get_harvest(42) is None

    statement = session.scalar.call_args.args[0]

    assert where_conditions(compile_sql(statement)) == {
        "harvests.id = 42",
        "harvests.is_deleted IS false",
    }


@pytest.mark.parametrize("operation", ["get", "list"])
def test_history_queries_include_deleted_references(repository, session, operation):
    if operation == "get":
        repository.get_harvest(42)
        statement = session.scalar.call_args.args[0]
    else:
        repository.list_harvests(limit=50, offset=0)
        statement = session.scalars.call_args.args[0]

    options = statement.get_execution_options()

    assert options["include_deleted"] is True
    assert options["populate_existing"] is True

    sql = compile_sql(statement)

    joins = sql.split(" FROM ", 1)[1]
    joins = joins.split(" WHERE ", 1)[0]

    assert "LEFT OUTER JOIN farms" in joins
    assert "LEFT OUTER JOIN crops" in joins
    assert "LEFT OUTER JOIN quality_grades" in joins

    assert "is_deleted" not in joins

    assert "harvests.is_deleted IS false" in where_conditions(sql)


@pytest.mark.parametrize(
    ("kind", "table"),
    [
        ("farm", "farms"),
        ("crop", "crops"),
        ("quality_grade", "quality_grades"),
    ],
)
@pytest.mark.parametrize("exists", [True, False])
def test_reference_checks_require_active_rows(repository, session, kind, table, exists):
    session.scalar.return_value = 42 if exists else None

    assert repository.reference_exists(kind, 42) is exists

    statement = session.scalar.call_args.args[0]

    assert where_conditions(compile_sql(statement)) == {
        f"{table}.id = 42",
        f"{table}.is_deleted IS false",
    }

    assert not statement.get_execution_options().get("include_deleted", False)


def test_add_harvest(repository, session):
    values = {
        "farm_id": 1,
        "crop_id": 2,
        "quality_grade_id": 3,
        "weight_kg": Decimal("12.50"),
        "harvested_at": 100,
        "created_at": 1000,
        "updated_at": 1000,
    }

    loaded = Harvest(id=42, **values)

    def assign_id(harvest):
        harvest.id = 42

    session.add.side_effect = assign_id
    session.scalar.return_value = loaded

    result = repository.add_harvest(values)

    added = session.add.call_args.args[0]

    assert isinstance(added, Harvest)

    for field, value in values.items():
        assert getattr(added, field) == value

    session.commit.assert_called_once_with()

    assert result is loaded

    statement = session.scalar.call_args.args[0]

    assert where_conditions(compile_sql(statement)) == {
        "harvests.id = 42",
        "harvests.is_deleted IS false",
    }


def test_update_harvest(repository, session):
    harvest = Harvest(
        id=42,
        farm_id=1,
        weight_kg=Decimal("12.50"),
        created_at=1000,
        updated_at=1000,
    )

    session.scalar.return_value = harvest

    result = repository.update_harvest(
        42,
        {
            "farm_id": 2,
            "weight_kg": Decimal("15.25"),
            "updated_at": 1100,
        },
    )

    assert result is harvest
    assert harvest.farm_id == 2
    assert harvest.weight_kg == Decimal("15.25")
    assert harvest.created_at == 1000
    assert harvest.updated_at == 1100

    session.commit.assert_called_once_with()
    session.expire.assert_called_once_with(harvest)

    assert session.scalar.call_count == 2


def test_update_missing_harvest(repository, session):
    session.scalar.return_value = None

    assert repository.update_harvest(42, {"weight_kg": Decimal("10")}) is None

    session.commit.assert_not_called()
    session.expire.assert_not_called()


def test_soft_delete_harvest(repository, session):
    harvest = Harvest(
        id=42,
        is_deleted=False,
        created_at=1000,
        updated_at=1000,
    )

    session.scalar.return_value = harvest

    repository.soft_delete_harvest(42, now=2000)

    assert harvest.is_deleted is True
    assert harvest.updated_at == 2000
    assert harvest.created_at == 1000

    session.commit.assert_called_once_with()
    session.delete.assert_not_called()


def test_soft_delete_missing_harvest(repository, session):
    session.scalar.return_value = None

    repository.soft_delete_harvest(42, now=2000)

    session.commit.assert_not_called()
    session.delete.assert_not_called()
