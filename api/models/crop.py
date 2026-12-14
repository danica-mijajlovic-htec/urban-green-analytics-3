from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.reference import CropCategory


class Crop(CommonColumns, Base):
    __tablename__ = "crops"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    crop_category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crop_categories.id")
    )
    description: Mapped[str] = mapped_column(Text)

    crop_category: Mapped[CropCategory] = relationship()
