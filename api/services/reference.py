from typing import Any, Protocol

from api.schemas.common import ResponseSchema
from api.schemas.pagination import Page, PaginationParams


class ReferenceStore(Protocol):
    def list_reference(
        self, kind: str, *, limit: int, offset: int
    ) -> tuple[list[Any], int]: ...


class ReferenceService:
    def __init__(self, store: ReferenceStore) -> None:
        self.store = store

    def list_values(
        self, kind: str, schema: type[ResponseSchema], params: PaginationParams
    ) -> Page:
        rows, total = self.store.list_reference(
            kind, limit=params.limit, offset=params.offset
        )
        return Page[schema](
            items=[schema.model_validate(row) for row in rows],
            total=total,
            limit=params.limit,
            offset=params.offset,
        )
