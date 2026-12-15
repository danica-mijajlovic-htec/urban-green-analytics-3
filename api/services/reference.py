from typing import Any, Protocol

from pydantic import BaseModel

from api.models import CommonColumns
from api.pagination import PageParams
from api.schemas.common import Page


class ReferenceStore(Protocol):
    def list(
        self, model: type[CommonColumns], page: PageParams
    ) -> tuple[list[Any], int]: ...


def list_values[OutT: BaseModel](
    store: ReferenceStore,
    model: type[CommonColumns],
    schema: type[OutT],
    page: PageParams,
) -> Page[OutT]:
    rows, total = store.list(model, page)
    return Page[schema](
        items=[schema.model_validate(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )
