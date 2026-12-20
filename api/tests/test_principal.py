from types import SimpleNamespace

import pytest

from api.authorization import Action, Permission, Principal, Resource
from api.routers.authz import get_principal
from api.services.auth import AuthService
from api.tests.conftest import TEST_JWT_SECRET
from api.tests.fake_user_store import FakeUserStore


@pytest.fixture
def store() -> FakeUserStore:
    return FakeUserStore()


@pytest.fixture
def service(store) -> AuthService:
    return AuthService(store, secret=TEST_JWT_SECRET, token_minutes=15)


def test_an_admin_has_one_permission_without_a_farm(service, store):
    principal = service.principal_for(store.users[1])

    assert principal == Principal(1, (Permission("admin", None),))


def test_a_manager_has_one_permission_per_farm(service, store):
    principal = service.principal_for(store.users[2])

    assert principal.permissions == (
        Permission("manager", 1),
        Permission("manager", 2),
    )
    assert principal.require(Resource.HARVEST, Action.READ).farm_ids == {1, 2}


def test_an_operator_has_a_single_farm(service, store):
    principal = service.principal_for(store.users[3])

    assert principal.permissions == (Permission("operator", 1),)


def test_a_user_with_no_permissions_has_an_empty_principal(service):
    principal = service.principal_for(SimpleNamespace(id=99))

    assert principal.permissions == ()


def test_get_principal_builds_it_from_the_signed_in_user(service, store):
    assert get_principal(store.users[3], service) == service.principal_for(
        store.users[3]
    )
