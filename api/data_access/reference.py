from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_session
from api.models import CommonColumns
from api.pagination import PageParams


class ReferenceRepository:
    """Reads any reference table, such as cities or sensor types."""

    def __init__(self, session: Session):
        self.session = session

    def list(
        self, model: type[CommonColumns], page: PageParams
    ) -> tuple[list[Any], int]:
        total = self.session.scalar(select(func.count(model.id)))
        rows = self.session.scalars(
            select(model)
            .order_by(model.name, model.id)
            .limit(page.limit)
            .offset(page.offset)
        ).all()
        return list(rows), total or 0


def get_reference_repository(
    session: Annotated[Session, Depends(get_session)],
) -> ReferenceRepository:
    return ReferenceRepository(session)
