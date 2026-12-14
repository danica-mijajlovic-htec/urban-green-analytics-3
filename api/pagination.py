from dataclasses import dataclass
from typing import Annotated

from fastapi import Query

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


@dataclass(frozen=True)
class PageParams:
    limit: int
    offset: int


def page_params(
    limit: Annotated[
        int, Query(ge=1, le=MAX_LIMIT, description="Maximum number of items")
    ] = DEFAULT_LIMIT,
    offset: Annotated[
        int,
        Query(ge=0, description="Numbers of items to skip"),
    ] = 0,
):
    return PageParams(limit=limit, offset=offset)
