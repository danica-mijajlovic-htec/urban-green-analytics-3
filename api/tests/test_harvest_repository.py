import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# importing the module registers the hook that hides deleted rows
from api.data_access import soft_delete  # noqa: F401
from api.data_access.harvests import HarvestRepository
from api.models import Base, Harvest, QualityGrade

# SQLite has no exact decimals and warns about it, Postgres does not
pytestmark = pytest.mark.filterwarnings("ignore:Dialect sqlite")


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def harvest(harvest_id, **values):
    columns = {
        "farm_id": 1,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 10,
        "harvested_at": 100,
        "created_at": 200,
        "updated_at": 200,
        "is_deleted": False,
    }
    return Harvest(id=harvest_id, **{**columns, **values})


def list_ids(repository, **overrides):
    params = {
        "limit": 50,
        "offset": 0,
        "farm_id": None,
        "crop_id": None,
        "quality_grade_id": None,
        "harvested_from": None,
        "harvested_to": None,
        "sort": "harvested_at",
        **overrides,
    }
    rows, total = repository.list_harvests(**params)
    return [row.id for row in rows], total


def test_deleted_harvests_are_hidden_everywhere(session):
    session.add_all([harvest(1), harvest(2, is_deleted=True)])
    session.add_all(
        [
            QualityGrade(id=1, name="A", description="x", created_at=1, updated_at=1),
            QualityGrade(
                id=2,
                name="B",
                description="x",
                created_at=1,
                updated_at=1,
                is_deleted=True,
            ),
        ]
    )
    session.commit()
    repository = HarvestRepository(session)

    assert list_ids(repository) == ([1], 1)
    assert list_ids(repository, farm_id=1) == ([1], 1)
    assert repository.get_harvest(2) is None
    assert repository.reference_exists("quality_grade", 1) is True
    assert repository.reference_exists("quality_grade", 2) is False


def test_filters_narrow_the_list_and_the_total(session):
    session.add_all(
        [
            harvest(1, farm_id=1, crop_id=1, quality_grade_id=1, harvested_at=100),
            harvest(2, farm_id=2, crop_id=1, quality_grade_id=1, harvested_at=200),
            harvest(3, farm_id=2, crop_id=2, quality_grade_id=2, harvested_at=300),
        ]
    )
    session.commit()
    repository = HarvestRepository(session)

    assert list_ids(repository, farm_id=2) == ([2, 3], 2)
    assert list_ids(repository, crop_id=2) == ([3], 1)
    assert list_ids(repository, quality_grade_id=1) == ([1, 2], 2)
    assert list_ids(repository, farm_id=2, crop_id=1) == ([2], 1)


def test_the_time_range_includes_both_ends(session):
    session.add_all([harvest(i, harvested_at=i * 100) for i in (1, 2, 3, 4)])
    session.commit()
    repository = HarvestRepository(session)

    assert list_ids(repository, harvested_from=200, harvested_to=300) == ([2, 3], 2)
    assert list_ids(repository, harvested_from=250) == ([3, 4], 2)
    assert list_ids(repository, harvested_to=100) == ([1], 1)


def test_sorting_breaks_ties_by_id_in_the_same_direction(session):
    session.add_all(
        [
            harvest(1, harvested_at=100, weight_kg=5),
            harvest(2, harvested_at=200, weight_kg=5),
            harvest(3, harvested_at=200, weight_kg=9),
        ]
    )
    session.commit()
    repository = HarvestRepository(session)

    assert list_ids(repository, sort="harvested_at")[0] == [1, 2, 3]
    assert list_ids(repository, sort="-harvested_at")[0] == [3, 2, 1]
    assert list_ids(repository, sort="weight_kg")[0] == [1, 2, 3]
    assert list_ids(repository, sort="-weight_kg")[0] == [3, 2, 1]


def test_paging_returns_the_slice_and_the_full_total(session):
    session.add_all([harvest(i, harvested_at=i) for i in range(1, 6)])
    session.commit()
    repository = HarvestRepository(session)

    assert list_ids(repository, limit=2, offset=2) == ([3, 4], 5)
