import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.data_access.soft_delete  # noqa: F401
from api.data_access.users import UserRepository
from api.models import Base, Role, User, UserPermission
from api.services.access import Action, Resource
from api.services.auth import AuthService
from api.services.passwords import password_hash

TIMES = {"created_at": 1, "updated_at": 1, "is_deleted": False}
EMAIL = "ana@example.com"
PASSWORD = "urbangreen"
SECRET = "test-secret-that-is-long-enough-for-hs256"


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.add_all(
                [
                    Role(id=1, name="manager", description="-", **TIMES),
                    Role(id=2, name="operator", description="-", **TIMES),
                    User(
                        id=1,
                        email=EMAIL,
                        full_name="Ana",
                        password_hash=password_hash.hash(PASSWORD),
                        **TIMES,
                    ),
                    # Manager on farm 1, operator on farm 2.
                    UserPermission(id=1, user_id=1, farm_id=1, role_id=1, **TIMES),
                    UserPermission(id=2, user_id=1, farm_id=2, role_id=2, **TIMES),
                ]
            )
            session.commit()
            yield session
    finally:
        engine.dispose()


def signed_in_user(session):
    """Log in and read the user back from the token, like a request."""
    service = AuthService(UserRepository(session), secret=SECRET, token_minutes=15)
    token = service.login(EMAIL, PASSWORD).access_token
    session.expire_all()  # read the permissions again, like a new request
    return service.current_user(token)


def test_a_user_gets_the_role_they_hold_on_each_farm(session):
    user = signed_in_user(session)

    assert user.farms_for(Resource.HARVESTS, Action.READ) == {1, 2}
    assert user.farms_for(Resource.HARVESTS, Action.WRITE) == {2}


def test_a_revoked_permission_stops_granting_access(session):
    session.get(UserPermission, 2).is_deleted = True
    session.commit()

    user = signed_in_user(session)

    assert user.farms_for(Resource.HARVESTS, Action.READ) == {1}
    assert user.farms_for(Resource.HARVESTS, Action.WRITE) == set()


def test_a_deleted_role_stops_granting_access(session):
    session.get(Role, 2).is_deleted = True
    session.commit()

    user = signed_in_user(session)

    assert user.farms_for(Resource.HARVESTS, Action.WRITE) == set()
    assert user.roles_by_farm == {1: "manager"}


def test_the_query_itself_leaves_out_deleted_permissions(session):
    # Even with the global soft-delete filter switched off for this
    # query, the repository's own condition keeps the revoked one out.
    session.get(UserPermission, 2).is_deleted = True
    session.commit()

    permissions = UserRepository(session).get_permissions(1)

    assert permissions == [(1, "manager")]
