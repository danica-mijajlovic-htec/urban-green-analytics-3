import pytest

from api.authorization import (
    EVERY_FARM,
    Access,
    FarmScope,
    Principal,
)

ADMIN = Principal.from_permissions(1, [(None, "admin")])
MANAGER = Principal.from_permissions(2, [(35, "manager"), (36, "manager")])
OPERATOR = Principal.from_permissions(3, [(35, "operator")])
MIRA = Principal.from_permissions(4, [(35, "manager"), (37, "operator")])
NOBODY = Principal.from_permissions(5, [])

R, W = Access.READ, Access.WRITE


def farms(*ids: int) -> FarmScope:
    return FarmScope(frozenset(ids))


@pytest.mark.parametrize(
    ("who", "resource", "needed", "expected"),
    [
        (ADMIN, "farms", W, EVERY_FARM),
        (ADMIN, "sensors", W, EVERY_FARM),
        (ADMIN, "harvests", W, EVERY_FARM),
        (MANAGER, "farms", R, farms(35, 36)),
        (MANAGER, "farms", W, farms()),
        (MANAGER, "sensors", R, farms(35, 36)),
        (MANAGER, "harvests", R, farms(35, 36)),
        (MANAGER, "harvests", W, farms()),
        (OPERATOR, "farms", R, farms(35)),
        (OPERATOR, "sensors", R, farms()),
        (OPERATOR, "harvests", W, farms(35)),
        (MIRA, "sensors", R, farms(35)),
        (MIRA, "harvests", R, farms(35, 37)),
        (MIRA, "harvests", W, farms(37)),
        (MIRA, "farms", W, farms()),
    ],
)
def test_farms_for(who, resource, needed, expected):
    assert who.farms_for(resource, needed) == expected


@pytest.mark.parametrize(
    ("who", "resource", "needed", "allowed"),
    [
        (ADMIN, "crops", W, True),
        (MANAGER, "crops", R, True),
        (MANAGER, "crops", W, False),
        (OPERATOR, "crops", R, True),
        (OPERATOR, "sensors", R, False),
        (OPERATOR, "reference", R, True),
        (ADMIN, "reference", W, False),
        (NOBODY, "reference", R, False),
        (ADMIN, "something-new", R, False),
    ],
)
def test_may(who, resource, needed, allowed):
    assert who.may(resource, needed) is allowed


def test_from_permissions_reads_admin_and_farm_roles():
    assert ADMIN.is_admin is True
    assert ADMIN.roles_by_farm == {}
    assert MIRA.is_admin is False
    assert MIRA.roles_by_farm == {
        35: frozenset({"manager"}),
        37: frozenset({"operator"}),
    }


def test_scope_includes():
    assert EVERY_FARM.includes(99)
    assert farms(35).includes(35)
    assert not farms(35).includes(36)
    assert farms().is_empty
    assert not EVERY_FARM.is_empty


@pytest.mark.parametrize("row", [(35, "admin"), (None, "manager"), (None, "operator")])
def test_a_row_that_does_not_fit_the_model_grants_nothing(row):
    odd = Principal.from_permissions(6, [row])

    assert odd.is_admin is False
    assert odd.roles_by_farm == {}
    for resource in ("farms", "sensors", "crops", "harvests", "reference"):
        assert not odd.may(resource, Access.READ)
