from dataclasses import dataclass
from typing import Annotated

from fastapi import Query

from api.schemas.common import MAX_ID

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


@dataclass(frozen=True)
class PageParams:
    limit: int
    offset: int


def page_params(
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_LIMIT, description="Maximum number of items."),
    ] = DEFAULT_LIMIT,
    offset: Annotated[
        int,
        Query(ge=0, le=MAX_ID, description="Number of items to skip."),
    ] = 0,
) -> PageParams:
    return PageParams(limit=limit, offset=offset)
