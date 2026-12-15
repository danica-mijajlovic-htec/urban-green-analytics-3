from collections.abc import Callable, Sequence
from typing import Any

from api.schemas.common import PageParams


def build_page(items: Sequence[Any], total: int, params: PageParams) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "limit": params.limit,
        "offset": params.offset,
    }


def list_page(
    fetch: Callable[[int, int], tuple[Sequence[Any], int]], params: PageParams
) -> dict[str, Any]:
    items, total = fetch(params.limit, params.offset)
    return build_page(items, total, params)
