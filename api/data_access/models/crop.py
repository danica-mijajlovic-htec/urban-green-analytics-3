from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.data_access.models.base import BaseModel
from api.data_access.models.reference import CropCategory


class Crop(BaseModel):
    """Crop grown on a farm."""

    __tablename__ = "crops"

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )

    crop_category_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("crop_categories.id"),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    crop_category: Mapped[CropCategory] = relationship(
        lazy="raise",
    )
