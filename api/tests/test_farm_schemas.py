from decimal import Decimal

import pytest
from pydantic import ValidationError

from api.models import City, Farm, GrowingSystemType, InfrastructureType
from api.schemas.farms import FarmCreate, FarmOut, FarmUpdate

VALID_FARM = {
    "name": "UG Farm 101",
    "location": {
        "street_address": "Torstrasse 1",
        "city_id": 4,
        "latitude": 52.52,
        "longitude": 13.405,
    },
    "infrastructure_type_id": 2,
    "growing_system_type_id": 1,
    "floor_area_sq_m": 450,
    "growing_beds": 30,
}


def test_farm_create_accepts_valid_input():
    farm = FarmCreate.model_validate(VALID_FARM)

    assert farm.name == "UG Farm 101"
    assert farm.location.city_id == 4


def test_farm_create_strips_whitespace_from_the_name():
    farm = FarmCreate.model_validate({**VALID_FARM, "name": "  UG Farm 101  "})

    assert farm.name == "UG Farm 101"


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"floor_area_sq_m": 0},
        {"growing_beds": -1},
        {"infrastructure_type_id": 0},
        {"id": 5},
        {"created_at": 0},
    ],
)
def test_farm_create_rejects_invalid_input(change):
    with pytest.raises(ValidationError):
        FarmCreate.model_validate({**VALID_FARM, **change})


@pytest.mark.parametrize(
    "change",
    [
        {"latitude": 91},
        {"longitude": -181},
        {"street_address": ""},
        {"city_id": 0},
    ],
)
def test_farm_create_rejects_invalid_location(change):
    data = {**VALID_FARM, "location": {**VALID_FARM["location"], **change}}

    with pytest.raises(ValidationError):
        FarmCreate.model_validate(data)


def test_farm_update_keeps_only_the_fields_that_were_sent():
    update = FarmUpdate.model_validate({"name": "New name"})

    assert update.model_dump(exclude_unset=True) == {"name": "New name"}


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"location": {"city_id": None}},
        {"unknown_field": 1},
    ],
)
def test_farm_update_rejects_nulls_and_unknown_fields(body):
    with pytest.raises(ValidationError):
        FarmUpdate.model_validate(body)


def test_farm_out_is_built_from_the_database_row():
    farm = Farm(
        id=7,
        name="UG Farm 101",
        street_address="Torstrasse 1",
        city_id=4,
        latitude=Decimal("52.520000"),
        longitude=Decimal("13.405000"),
        infrastructure_type_id=2,
        growing_system_type_id=1,
        floor_area_sq_m=450,
        growing_beds=30,
        created_at=1797249600,
        updated_at=1797249600,
        city=City(id=4, name="Berlin", region="Berlin", country="Germany"),
        infrastructure_type=InfrastructureType(
            id=2, name="Aeroponic Facility", description="-"
        ),
        growing_system_type=GrowingSystemType(id=1, name="Hydroponic", description="-"),
    )

    out = FarmOut.from_model(farm).model_dump(mode="json")

    assert out["location"]["city"]["name"] == "Berlin"
    assert out["location"]["latitude"] == 52.52
    assert out["infrastructure_type"] == {"id": 2, "name": "Aeroponic Facility"}
    assert out["created_at"] == "2026-12-14T12:00:00Z"
    assert "city_id" not in out
    assert "is_deleted" not in out
