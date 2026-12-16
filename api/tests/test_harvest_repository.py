import os
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from api.data_access.harvests import HarvestRepository
from api.models import (
    Base,
    City,
    Crop,
    CropCategory,
    Farm,
    GrowingSystemType,
    Harvest,
    InfrastructureType,
    QualityGrade,
)
from api.schemas.harvests import HarvestRead


@pytest.fixture
def db_session():
    database_url = os.environ.get("HARVEST_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("HARVEST_TEST_DATABASE_URL is not configured.")

    engine = create_engine(database_url)

    try:
        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                schema = f"harvest_test_{uuid4().hex}"
                connection.execute(CreateSchema(schema))

                connection = connection.execution_options(
                    schema_translate_map={None: schema}
                )

                Base.metadata.create_all(connection)

                with Session(
                    bind=connection,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    yield session

            finally:
                transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def repository(db_session):
    return HarvestRepository(db_session)


@pytest.fixture
def seed(db_session):
    def add(model, **values):
        row = model(
            **{
                "created_at": 1000,
                "updated_at": 1000,
                **values,
            }
        )
        db_session.add(row)
        db_session.flush()
        return row.id

    city_id = add(
        City,
        name="Belgrade",
        region="Belgrade",
        country="Serbia",
    )

    infrastructure_id = add(
        InfrastructureType,
        name="Greenhouse",
        description="Test infrastructure.",
    )

    growing_system_id = add(
        GrowingSystemType,
        name="Hydroponics",
        description="Test growing system.",
    )

    category_id = add(
        CropCategory,
        name="Vegetables",
        description="Test category.",
    )

    farm_values = {
        "street_address": "Test street",
        "city_id": city_id,
        "latitude": Decimal("44.800000"),
        "longitude": Decimal("20.400000"),
        "infrastructure_type_id": infrastructure_id,
        "growing_system_type_id": growing_system_id,
        "floor_area_sq_m": 100,
        "growing_beds": 10,
    }

    farm1 = add(Farm, name="Farm A", **farm_values)
    farm2 = add(Farm, name="Farm B", **farm_values)

    crop1 = add(
        Crop,
        name="Tomato",
        crop_category_id=category_id,
        description="Test tomato.",
    )

    crop2 = add(
        Crop,
        name="Basil",
        crop_category_id=category_id,
        description="Test basil.",
    )

    grade1 = add(
        QualityGrade,
        name="Premium",
        description="Highest quality.",
    )

    grade2 = add(
        QualityGrade,
        name="Standard",
        description="Standard quality.",
    )

    ids = {
        "farm1": farm1,
        "farm2": farm2,
        "crop1": crop1,
        "crop2": crop2,
        "grade1": grade1,
        "grade2": grade2,
    }

    rows = [
        ("h1", farm1, crop1, grade1, 100, 25, 1100, False),
        ("h2", farm1, crop1, grade1, 200, 20, 1000, False),
        ("h3", farm1, crop1, grade1, 200, 20, 1000, False),
        ("h4", farm1, crop1, grade1, 300, 5, 1200, False),
        ("h5", farm2, crop1, grade1, 150, 15, 1000, False),
        ("h6", farm1, crop2, grade1, 150, 40, 1000, False),
        ("h7", farm1, crop1, grade2, 150, 10, 1000, False),
        ("deleted", farm1, crop1, grade1, 150, 10, 1000, True),
    ]

    for key, farm, crop, grade, harvested, weight, created, deleted in rows:
        ids[key] = add(
            Harvest,
            farm_id=farm,
            crop_id=crop,
            quality_grade_id=grade,
            harvested_at=harvested,
            weight_kg=Decimal(weight),
            created_at=created,
            updated_at=created,
            is_deleted=deleted,
        )

    db_session.commit()
    db_session.expunge_all()

    return ids


def test_list_excludes_deleted_harvests(repository, seed):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
    )

    assert total == 7
    assert len(rows) == 7
    assert seed["deleted"] not in [row.id for row in rows]


def test_get_excludes_deleted_harvests(repository, seed):
    assert repository.get_harvest(seed["deleted"]) is None


@pytest.mark.parametrize(
    ("field", "key", "expected"),
    [
        (
            "farm_id",
            "farm1",
            ["h1", "h2", "h3", "h4", "h6", "h7"],
        ),
        (
            "crop_id",
            "crop1",
            ["h1", "h2", "h3", "h4", "h5", "h7"],
        ),
        (
            "quality_grade_id",
            "grade1",
            ["h1", "h2", "h3", "h4", "h5", "h6"],
        ),
    ],
)
def test_reference_filters(repository, seed, field, key, expected):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
        sort_by="id",
        sort_order="asc",
        **{field: seed[key]},
    )

    assert [row.id for row in rows] == [seed[name] for name in expected]
    assert total == len(expected)


def test_inclusive_lower_time_bound(repository, seed):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
        harvested_from=200,
        sort_by="harvested_at",
        sort_order="asc",
    )

    assert [row.id for row in rows] == [
        seed["h2"],
        seed["h3"],
        seed["h4"],
    ]
    assert total == 3


def test_inclusive_upper_time_bound(repository, seed):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
        harvested_to=100,
    )

    assert [row.id for row in rows] == [seed["h1"]]
    assert total == 1


def test_combined_filters_and_inclusive_range(repository, seed):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
        farm_id=seed["farm1"],
        crop_id=seed["crop1"],
        quality_grade_id=seed["grade1"],
        harvested_from=100,
        harvested_to=200,
        sort_by="harvested_at",
        sort_order="asc",
    )

    assert [row.id for row in rows] == [
        seed["h1"],
        seed["h2"],
        seed["h3"],
    ]
    assert total == 3


@pytest.mark.parametrize(
    ("sort_by", "expected"),
    [
        ("id", ["h1", "h2", "h3", "h4", "h5", "h6", "h7"]),
        (
            "harvested_at",
            ["h1", "h5", "h6", "h7", "h2", "h3", "h4"],
        ),
        (
            "created_at",
            ["h2", "h3", "h5", "h6", "h7", "h1", "h4"],
        ),
        (
            "weight_kg",
            ["h4", "h7", "h5", "h2", "h3", "h1", "h6"],
        ),
    ],
)
@pytest.mark.parametrize("sort_order", ["asc", "desc"])
def test_sorting(repository, seed, sort_by, expected, sort_order):
    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    expected_ids = [seed[name] for name in expected]

    if sort_order == "desc":
        expected_ids.reverse()

    assert [row.id for row in rows] == expected_ids
    assert total == 7


def test_filtered_pagination(repository, seed):
    rows, total = repository.list_harvests(
        limit=2,
        offset=1,
        farm_id=seed["farm1"],
        crop_id=seed["crop1"],
        quality_grade_id=seed["grade1"],
        harvested_from=100,
        harvested_to=200,
        sort_by="harvested_at",
        sort_order="desc",
    )

    assert [row.id for row in rows] == [
        seed["h2"],
        seed["h1"],
    ]
    assert total == 3


def test_offset_beyond_results(repository, seed):
    rows, total = repository.list_harvests(
        limit=10,
        offset=100,
    )

    assert rows == []
    assert total == 7


def test_no_matching_results(repository, seed):
    rows, total = repository.list_harvests(
        limit=10,
        offset=0,
        harvested_from=500,
    )

    assert rows == []
    assert total == 0


@pytest.mark.parametrize(
    ("model", "kind", "key"),
    [
        (Farm, "farm", "farm1"),
        (Crop, "crop", "crop1"),
        (QualityGrade, "quality_grade", "grade1"),
    ],
)
def test_history_survives_deleted_reference(
    db_session, repository, seed, model, kind, key
):
    reference = db_session.get(model, seed[key])
    reference.is_deleted = True

    db_session.commit()
    db_session.expunge_all()

    harvest = repository.get_harvest(seed["h1"])

    assert harvest is not None
    assert getattr(harvest, kind).id == seed[key]
    assert getattr(harvest, kind).is_deleted is True

    response = HarvestRead.model_validate(harvest)
    assert getattr(response, kind).id == seed[key]

    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
    )

    assert total == 7
    assert seed["h1"] in [row.id for row in rows]

    for row in rows:
        HarvestRead.model_validate(row)

    assert repository.reference_exists(kind, seed[key]) is False


def test_active_references_exist(repository, seed):
    assert repository.reference_exists("farm", seed["farm1"])
    assert repository.reference_exists("crop", seed["crop1"])
    assert repository.reference_exists("quality_grade", seed["grade1"])


def test_repository_create_and_update(repository, seed):
    harvest = repository.add_harvest(
        {
            "farm_id": seed["farm1"],
            "crop_id": seed["crop1"],
            "quality_grade_id": seed["grade1"],
            "weight_kg": Decimal("12.50"),
            "harvested_at": 100,
            "created_at": 1000,
            "updated_at": 1000,
        }
    )

    assert harvest.id is not None
    assert harvest.farm.id == seed["farm1"]
    assert harvest.weight_kg == Decimal("12.50")

    updated = repository.update_harvest(
        harvest.id,
        {
            "farm_id": seed["farm2"],
            "weight_kg": Decimal("15.25"),
            "updated_at": 1100,
        },
    )

    assert updated is not None
    assert updated.farm.id == seed["farm2"]
    assert updated.weight_kg == Decimal("15.25")
    assert updated.created_at == 1000
    assert updated.updated_at == 1100


def test_repository_soft_delete(db_session, repository, seed):
    harvest_id = seed["h1"]

    repository.soft_delete_harvest(harvest_id, now=2000)

    assert repository.get_harvest(harvest_id) is None

    stored = db_session.scalar(
        select(Harvest)
        .where(Harvest.id == harvest_id)
        .execution_options(include_deleted=True)
    )

    assert stored is not None
    assert stored.is_deleted is True
    assert stored.updated_at == 2000

    rows, total = repository.list_harvests(
        limit=100,
        offset=0,
    )

    assert total == 6
    assert harvest_id not in [row.id for row in rows]

    assert (
        repository.update_harvest(
            harvest_id,
            {"weight_kg": Decimal("10")},
        )
        is None
    )
