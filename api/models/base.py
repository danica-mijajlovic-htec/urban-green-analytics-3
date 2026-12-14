import time

from sqlalchemy import BigInteger, Boolean, Identity
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now_epoch():
    """Current time as epoch seconds"""
    return int(time.time())


class Base(DeclarativeBase):
    pass


class CommonColumns:
    """Columns every table has"""

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now_epoch)
    updated_at: Mapped[int] = mapped_column(
        BigInteger, default=now_epoch, onupdate=now_epoch
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
