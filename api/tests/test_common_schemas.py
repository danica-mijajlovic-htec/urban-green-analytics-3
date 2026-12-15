import pytest
from pydantic import ValidationError

from api.schemas.common import (
    PaginatedResponse,
    PaginationParams,
)


def test_default_pagination():
    params = PaginationParams()

    assert params.limit == 20
    assert params.offset == 0


def test_custom_pagination():
    params = PaginationParams(limit=50, offset=100)

    assert params.limit == 50
    assert params.offset == 100


@pytest.mark.parametrize(
    "values",
    [
        {"limit": 0},
        {"limit": -1},
        {"limit": 101},
        {"limit": "invalid"},
        {"offset": -1},
        {"offset": "invalid"},
        {"unknown": 10},
    ],
)
def test_invalid_pagination(values):
    with pytest.raises(ValidationError):
        PaginationParams(**values)


def test_paginated_response():
    response = PaginatedResponse[str](
        items=["Arugula", "Basil"],
        total=19,
        limit=2,
        offset=0,
    )

    assert response.model_dump() == {
        "items": ["Arugula", "Basil"],
        "total": 19,
        "limit": 2,
        "offset": 0,
    }


def test_empty_paginated_response():
    response = PaginatedResponse[str](
        items=[],
        total=0,
        limit=20,
        offset=0,
    )

    assert response.items == []
    assert response.total == 0
