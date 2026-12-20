import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.farms import FarmRepository
from api.models import Base, City, Farm, GrowingSystemType, InfrastructureType

TIMES = {"created_at": 1, "updated_at": 1, "is_deleted": False}


def farm(farm_id):
    return Farm(
        id=farm_id,
        name=f"Farm {farm_id}",
        street_address="Street 1",
        city_id=1,
        latitude=52.5,
        longitude=13.3,
        infrastructure_type_id=1,
        growing_system_type_id=1,
        floor_area_sq_m=100,
        growing_beds=10,
        **TIMES,
    )


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    City(id=1, name="Berlin", region="Berlin", country="DE", **TIMES),
                    InfrastructureType(id=1, name="Hall", description="-", **TIMES),
                    GrowingSystemType(id=1, name="Vertical", description="-", **TIMES),
                    *(farm(n) for n in range(1, 5)),
                ]
            )
            session.commit()
            yield FarmRepository(session)
    finally:
        engine.dispose()


def list_farms(repository, farm_ids, limit=50):
    return repository.list_farms(
        limit=limit,
        offset=0,
        city_id=None,
        infrastructure_type_id=None,
        growing_system_type_id=None,
        name=None,
        farm_ids=farm_ids,
    )


def test_the_query_keeps_only_the_given_farms_and_counts_only_them(repository):
    farms, total = list_farms(repository, frozenset({2, 4}), limit=1)

    assert [f.id for f in farms] == [2]
    assert total == 2


def test_no_farms_means_an_empty_list(repository):
    assert list_farms(repository, frozenset()) == ([], 0)


def test_none_means_every_farm(repository):
    _, total = list_farms(repository, None)

    assert total == 4


def test_a_farm_outside_the_given_farms_is_not_found(repository):
    assert repository.get_farm(3, farm_ids=frozenset({1})) is None
    assert repository.get_farm(1, farm_ids=frozenset({1})).id == 1
