import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.users import UserRepository
from api.models import Base, Farm, Role, User, UserPermission

STAMPS = {"created_at": 1, "updated_at": 1}


def farm(farm_id: int, deleted: bool = False) -> Farm:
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
        is_deleted=deleted,
        **STAMPS,
    )


def role(role_id: int, name: str) -> Role:
    return Role(id=role_id, name=name, description="Role.", is_deleted=False, **STAMPS)


def user(user_id: int) -> User:
    return User(
        id=user_id,
        email=f"user{user_id}@example.com",
        full_name="User",
        password_hash="x",
        is_deleted=False,
        **STAMPS,
    )


def permission(
    permission_id: int,
    user_id: int,
    role_id: int,
    farm_id: int | None,
    deleted: bool = False,
) -> UserPermission:
    return UserPermission(
        id=permission_id,
        user_id=user_id,
        role_id=role_id,
        farm_id=farm_id,
        is_deleted=deleted,
        **STAMPS,
    )


@pytest.fixture
def repository():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    role(1, "admin"),
                    role(2, "manager"),
                    role(3, "operator"),
                    farm(1),
                    farm(2),
                    farm(3, deleted=True),
                    *[user(i) for i in (1, 2, 3, 4)],
                    permission(1, 1, 1, None),
                    permission(2, 2, 2, 1),
                    permission(3, 2, 2, 2),
                    permission(4, 2, 2, 3),  # farm 3 is deleted
                    permission(5, 3, 3, 1),
                    permission(6, 3, 3, 2, deleted=True),
                ]
            )
            session.commit()
            yield UserRepository(session)
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("user_id", "expected"),
    [
        (1, [("admin", None)]),
        (2, [("manager", 1), ("manager", 2)]),
        (3, [("operator", 1)]),
        (4, []),
        (99, []),
    ],
    ids=["admin", "manager-without-deleted-farm", "operator", "none", "unknown"],
)
def test_list_permissions(repository, user_id, expected):
    assert repository.list_permissions(user_id) == expected
