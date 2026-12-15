from sqlalchemy import func, select
from sqlalchemy.orm import Session


def fetch_page(
    session: Session, model: type, limit: int, offset: int, *filters, options=()
):
    total = session.scalar(select(func.count()).select_from(model).where(*filters))
    items = session.scalars(
        select(model)
        .where(*filters)
        .options(*options)
        .order_by(model.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return items, total
