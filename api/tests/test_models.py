from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from api.models import Base, CropCategory


def test_select_leaves_out_deleted_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                CropCategory(
                    id=1,
                    name="Herbs",
                    description="x",
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                CropCategory(
                    id=2,
                    name="Removed",
                    description="x",
                    created_at=1,
                    updated_at=1,
                    is_deleted=True,
                ),
            ]
        )
        session.commit()

        categories = session.scalars(select(CropCategory)).all()
    engine.dispose()
    assert [category.name for category in categories] == ["Herbs"]


def test_count_leaves_out_deleted_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                CropCategory(
                    id=1,
                    name="Herbs",
                    description="x",
                    created_at=1,
                    updated_at=1,
                    is_deleted=False,
                ),
                CropCategory(
                    id=2,
                    name="Removed",
                    description="x",
                    created_at=1,
                    updated_at=1,
                    is_deleted=True,
                ),
            ]
        )
        session.commit()

        total = session.scalar(select(func.count()).select_from(CropCategory))
    engine.dispose()
    assert total == 1


def test_include_deleted_option_returns_deleted_rows():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            CropCategory(
                id=1,
                name="Removed",
                description="x",
                created_at=1,
                updated_at=1,
                is_deleted=True,
            )
        )
        session.commit()

        statement = select(CropCategory).execution_options(include_deleted=True)
        categories = session.scalars(statement).all()

    engine.dispose()
    assert len(categories) == 1
