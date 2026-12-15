from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base, CommonColumns
from api.models.reference import CropCategory


class Crop(CommonColumns, Base):
    __tablename__ = "crops"

    name: Mapped[str]
    crop_category_id: Mapped[int] = mapped_column(ForeignKey("crop_categories.id"))
    description: Mapped[str]

    crop_category: Mapped[CropCategory] = relationship(lazy="raise")
