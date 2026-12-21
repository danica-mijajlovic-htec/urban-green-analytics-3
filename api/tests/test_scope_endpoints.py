from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

from api import db
from api.data_access.farm_scope import SCOPED_RESOURCES, limit_to_farms
from api.data_access.users import UserRepository
from api.exceptions import ForbiddenError
from api.main import app
from api.models import (
    Base,
    BigInt,
    City,
    Crop,
    CropCategory,
    Farm,
    GrowingSystemType,
    Harvest,
    InfrastructureType,
    QualityGrade,
    Role,
    Sensor,
    SensorType,
    UserPermission,
)
from api.routers.auth import get_current_user
from api.services.authorization import Principal

pytestmark = pytest.mark.usefixtures("database")

TIMES = {"created_at": 1000, "updated_at": 1000}


def principal(*grants) -> Principal:
    return Principal(user_id=1, grants=frozenset(grants))


MANAGER = principal(("manager", 1), ("manager", 2))
OPERATOR = principal(("operator", 2))
BOTH = principal(("manager", 1), ("operator", 2))

# Farms, sensors and harvests 1, 2 and 3 share their ids.
# A row's id says which farm it belongs to.
# Farm 2 is the operator's and farms 1 and 3 sit right next to it.
VISIBLE = [
    pytest.param(MANAGER, "farms", [1, 2], id="manager-farms"),
    pytest.param(OPERATOR, "farms", [2], id="operator-farms"),
    pytest.param(MANAGER, "sensors", [1, 2], id="manager-sensors"),
    pytest.param(BOTH, "sensors", [1], id="both-sensors"),
    pytest.param(MANAGER, "harvests", [1, 2], id="manager-harvests"),
    pytest.param(OPERATOR, "harvests", [2], id="operator-harvests"),
]

# A filter that picks out the rows of one farm.
FILTERS = {
    "farms": lambda farm: {"name": f"Farm {farm}"},
    "sensors": lambda farm: {"farm_id": farm},
    "harvests": lambda farm: {"farm_id": farm},
}


@pytest.fixture
def database(monkeypatch):
    # The test client runs requests in other threads, so they all
    # have to share this one in-memory database.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                City(id=1, name="Berlin", region="Berlin", country="Germany", **TIMES),
                InfrastructureType(
                    id=1, name="Greenhouse", description="Glass.", **TIMES
                ),
                GrowingSystemType(
                    id=1, name="Hydroponic", description="Water.", **TIMES
                ),
                CropCategory(id=1, name="Herbs", description="Herbs.", **TIMES),
                Crop(
                    id=1,
                    name="Basil",
                    crop_category_id=1,
                    description="Crop.",
                    **TIMES,
                ),
                QualityGrade(id=1, name="A", description="Grade.", **TIMES),
                SensorType(
                    id=1,
                    name="Temperature",
                    description="Air.",
                    unit="C",
                    normal_min=10,
                    normal_max=30,
                    **TIMES,
                ),
            ]
        )
        for farm_id in (1, 2, 3):
            session.add_all(
                [
                    Farm(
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
                    ),
                    Sensor(
                        id=farm_id,
                        farm_id=farm_id,
                        sensor_type_id=1,
                        serial_number=f"S-{farm_id}",
                        **TIMES,
                    ),
                    Harvest(
                        id=farm_id,
                        farm_id=farm_id,
                        crop_id=1,
                        quality_grade_id=1,
                        weight_kg=Decimal("10.00"),
                        harvested_at=100,
                        **TIMES,
                    ),
                ]
            )
        session.commit()
    monkeypatch.setattr("api.db.get_engine", lambda: engine)
    yield
    engine.dispose()


def sign_in(who: Principal) -> None:
    app.dependency_overrides[get_current_user] = lambda: who


def new_harvest(farm_id: int) -> dict:
    return {
        "farm_id": farm_id,
        "crop_id": 1,
        "quality_grade_id": 1,
        "weight_kg": 10,
        "harvested_at": 100,
    }


@pytest.mark.parametrize(("who", "resource", "ids"), VISIBLE)
def test_lists_and_totals_cover_only_the_assigned_farms(client, who, resource, ids):
    sign_in(who)

    body = client.get(f"/v1/{resource}").json()

    found = (sorted(item["id"] for item in body["items"]), body["total"])
    assert found == (ids, len(ids))


@pytest.mark.parametrize("resource", ["farms", "sensors", "harvests"])
def test_an_admin_sees_every_farm(client, resource):
    body = client.get(f"/v1/{resource}").json()

    found = (sorted(item["id"] for item in body["items"]), body["total"])
    assert found == ([1, 2, 3], 3)


@pytest.mark.parametrize(("who", "resource", "ids"), VISIBLE)
def test_a_lookup_outside_the_assigned_farms_is_a_404(client, who, resource, ids):
    sign_in(who)
    # 999 doesn't exist and has to look the same as a hidden farm.
    row_ids = (1, 2, 3, 999)

    statuses = {i: client.get(f"/v1/{resource}/{i}").status_code for i in row_ids}

    assert statuses == {i: 200 if i in ids else 404 for i in row_ids}


@pytest.mark.parametrize(("who", "resource", "ids"), VISIBLE)
def test_a_filter_cannot_reach_other_farms(client, who, resource, ids):
    sign_in(who)

    found = {}
    for farm in (1, 2, 3):
        body = client.get(f"/v1/{resource}", params=FILTERS[resource](farm)).json()
        found[farm] = ([item["id"] for item in body["items"]], body["total"])

    assert found == {
        farm: ([farm], 1) if farm in ids else ([], 0) for farm in (1, 2, 3)
    }


def test_an_operator_manages_harvests_on_their_farm(client):
    sign_in(OPERATOR)

    created = client.post("/v1/harvests", json=new_harvest(2))
    url = f"/v1/harvests/{created.json()['id']}"
    edited = client.patch(url, json={"weight_kg": 5})
    deleted = client.delete(url)

    statuses = (created.status_code, edited.status_code, deleted.status_code)
    assert statuses == (201, 200, 204)


@pytest.mark.parametrize("farm_id", [3, 999])
def test_an_operator_cannot_create_a_harvest_on_another_farm(client, farm_id):
    sign_in(OPERATOR)

    response = client.post("/v1/harvests", json=new_harvest(farm_id))

    details = response.json()["error"]["details"]
    assert response.status_code == 422
    assert [detail["field"] for detail in details] == ["body.farm_id"]


@pytest.mark.parametrize("farm_id", [3, 999])
def test_an_operator_cannot_move_a_harvest_to_another_farm(client, farm_id):
    sign_in(OPERATOR)

    response = client.patch("/v1/harvests/2", json={"farm_id": farm_id})

    assert response.status_code == 422


@pytest.mark.parametrize("harvest_id", [3, 999])
def test_an_operator_cannot_edit_or_delete_a_harvest_on_another_farm(
    client, harvest_id
):
    sign_in(OPERATOR)
    url = f"/v1/harvests/{harvest_id}"

    edited = client.patch(url, json={"weight_kg": 5})
    deleted = client.delete(url)

    assert (edited.status_code, deleted.status_code) == (404, 404)


@pytest.mark.parametrize(
    ("method", "url", "body"),
    [
        pytest.param("post", "/v1/harvests", new_harvest(1), id="create"),
        pytest.param("patch", "/v1/harvests/1", {"weight_kg": 5}, id="edit"),
        pytest.param("delete", "/v1/harvests/1", None, id="delete"),
        pytest.param("patch", "/v1/harvests/2", {"farm_id": 1}, id="move-in"),
        pytest.param("patch", "/v1/harvests/1", {"farm_id": 2}, id="move-out"),
    ],
)
def test_a_farm_where_the_user_is_only_a_manager_is_read_only(
    client, method, url, body
):
    sign_in(BOTH)

    response = client.request(method, url, json=body)

    assert response.status_code == 403


def test_an_admin_can_log_a_harvest_on_any_farm(client):
    response = client.post("/v1/harvests", json=new_harvest(3))

    assert response.status_code == 201


@pytest.mark.parametrize("url", ["/v1/crops", "/v1/crops/1", "/v1/quality-grades"])
@pytest.mark.parametrize("who", [MANAGER, OPERATOR])
def test_managers_and_operators_can_read_crops(client, who, url):
    sign_in(who)

    assert client.get(url).status_code == 200


@pytest.mark.parametrize("deleted", ["permission", "role"])
def test_a_deleted_permission_or_role_gives_no_access(deleted):
    role = Role(id=3, name="operator", description="Operator role", **TIMES)
    permission = UserPermission(id=1, user_id=7, farm_id=2, role_id=3, **TIMES)
    with Session(db.get_engine()) as session:
        session.add_all([role, permission])
        session.commit()
        users = UserRepository(session)
        assert users.get_permissions(7) == [("operator", 2)]

        {"role": role, "permission": permission}[deleted].is_deleted = True
        session.commit()

        assert users.get_permissions(7) == []


class Unlisted(Base):
    __tablename__ = "unlisted_things"

    id: Mapped[BigInt] = mapped_column(primary_key=True)
    farm_id: Mapped[BigInt]


def test_an_unlisted_model_with_a_farm_gets_no_farm():
    with Session(db.get_engine()) as plain:
        plain.add(Unlisted(id=1, farm_id=2))
        plain.commit()

    everything = {model: None for model in SCOPED_RESOURCES.values()}
    with Session(db.get_engine()) as session:
        limit_to_farms(session, readable=everything, writable=everything)

        assert session.scalars(select(Unlisted)).all() == []
        session.add(Unlisted(id=2, farm_id=2))
        with pytest.raises(ForbiddenError):
            session.commit()
