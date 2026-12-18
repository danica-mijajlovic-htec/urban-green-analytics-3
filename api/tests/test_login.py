import pytest

from api.data_access.farms import get_farm_repository
from api.data_access.users import get_user_repository
from api.main import app
from api.services import auth as auth_service
from api.services.security import DUMMY_HASH, hash_password, read_user_id
from api.tests.conftest import JWT_SECRET
from api.tests.fake_farm_store import FakeFarmSensorStore
from api.tests.fake_user_store import FakeUserStore

EMAIL = "erika.beckmann@urbangreen.de"
PASSWORD = "urbangreen"
INVALID = {
    "error": {
        "code": "unauthorized",
        "message": "Incorrect email or password.",
        "details": [],
    }
}


@pytest.fixture(scope="module")
def password_hash() -> str:
    return hash_password(PASSWORD)  # Argon2 is slow on purpose, so only once


@pytest.fixture
def user_store(anonymous_client, password_hash) -> FakeUserStore:
    fake = FakeUserStore()
    fake.add(id=7, email=EMAIL, password_hash=password_hash)
    app.dependency_overrides[get_user_repository] = lambda: fake
    return fake


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/v1/auth/login", data={"username": email, "password": password})


def test_login_returns_a_signed_token_with_an_expiry(anonymous_client, user_store):
    response = login(anonymous_client)

    body = response.json()
    assert response.status_code == 200
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    assert read_user_id(body["access_token"], JWT_SECRET) == 7


def test_the_token_from_login_opens_a_protected_endpoint(anonymous_client, user_store):
    app.dependency_overrides[get_farm_repository] = FakeFarmSensorStore
    access_token = login(anonymous_client).json()["access_token"]

    response = anonymous_client.get(
        "/v1/farms", headers={"Authorization": f"Bearer {access_token}"}
    )

    assert response.status_code == 200


def test_a_wrong_password_and_an_unknown_email_look_the_same(
    anonymous_client, user_store
):
    wrong_password = login(anonymous_client, password="no")
    unknown_email = login(anonymous_client, email="nobody@urbangreen.de")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == INVALID
    assert wrong_password.headers["www-authenticate"] == "Bearer"


def test_an_unknown_email_still_checks_a_hash(
    anonymous_client, user_store, monkeypatch
):
    checked = []
    monkeypatch.setattr(
        auth_service,
        "verify_password",
        lambda password, stored_hash: checked.append(stored_hash) or False,
    )

    login(anonymous_client, email="nobody@urbangreen.de")

    assert checked == [DUMMY_HASH]


@pytest.mark.parametrize(
    "data",
    [{"username": EMAIL}, {"password": PASSWORD}, {}],
    ids=["no password", "no email", "empty"],
)
def test_login_needs_an_email_and_a_password(anonymous_client, user_store, data):
    response = anonymous_client.post("/v1/auth/login", data=data)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert PASSWORD not in response.text


def test_login_ignores_capitals_and_surrounding_spaces_in_the_email(
    anonymous_client, user_store
):
    response = login(anonymous_client, email="  Erika.Beckmann@UrbanGreen.de ")

    assert response.status_code == 200
