from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from api.data_access.database_errors import database_operation
from api.data_access.models.crop import Crop
from api.data_access.models.reference import CropCategory
from api.errors import ApplicationError, ErrorCode


class CropRepository:
    """Provide database access for crop operations."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _select_crops(self):
        return select(Crop).options(joinedload(Crop.crop_category))

    def _find(self, crop_id: int, for_update: bool = False):
        statement = (
            self._select_crops()
            .where(Crop.id == crop_id)
            .execution_options(populate_existing=True)
        )

        if for_update:
            statement = statement.with_for_update(of=Crop)

        return self.session.scalars(statement).one_or_none()

    def _require(self, crop_id: int):
        crop = self._find(crop_id, for_update=True)

        if crop is None:
            raise ApplicationError(
                ErrorCode.RESOURCE_NOT_FOUND,
                "Crop was not found.",
            )

        return crop

    def list_crops(
        self,
        *,
        limit: int,
        offset: int,
        name: str | None = None,
        crop_category_id: int | None = None,
    ) -> tuple[list[Crop], int]:
        conditions = []

        if name is not None:
            conditions.append(Crop.name.icontains(name, autoescape=True))

        if crop_category_id is not None:
            conditions.append(Crop.crop_category_id == crop_category_id)

        with database_operation(self.session):
            count_statement = select(func.count(Crop.id)).where(*conditions)

            total = self.session.execute(count_statement).scalar_one()

            statement = (
                self._select_crops()
                .where(*conditions)
                .order_by(Crop.id)
                .limit(limit)
                .offset(offset)
            )

            crops = list(self.session.scalars(statement).all())

            return crops, total

    def get_crop(
        self,
        crop_id: int,
        for_update: bool = False,
    ) -> Crop | None:
        with database_operation(self.session):
            crop = self._find(crop_id, for_update)

            if crop is None:
                return None

            return crop

    def crop_category_exists(
        self,
        crop_category_id: int,
    ) -> bool:
        with database_operation(self.session):
            statement = select(CropCategory.id).where(
                CropCategory.id == crop_category_id
            )

            return self.session.scalars(statement).one_or_none() is not None

    def create_crop(
        self,
        data: dict[str, object],
        now: int,
    ) -> Crop:
        with database_operation(self.session):
            crop = Crop(
                **data,
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )

            self.session.add(crop)
            self.session.flush()

            return self._require(crop.id)

    def update_crop(
        self,
        crop_id: int,
        changes: dict[str, object],
        now: int,
    ) -> Crop:
        with database_operation(self.session):
            crop = self._require(crop_id)

            for field, value in changes.items():
                setattr(crop, field, value)

            crop.updated_at = max(now, crop.updated_at + 1)

            self.session.flush()

            return self._require(crop_id)

    def crop_has_harvests(self, crop_id: int) -> bool:
        """Check whether active harvests reference the crop."""
        with database_operation(self.session):
            statement = text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM harvests
                    WHERE crop_id = :crop_id
                      AND is_deleted = false
                )
                """
            )

            return self.session.execute(
                statement,
                {"crop_id": crop_id},
            ).scalar_one()

    def delete_crop(self, crop_id: int, now: int) -> None:
        with database_operation(self.session):
            crop = self._require(crop_id)

            crop.is_deleted = True
            crop.updated_at = max(now, crop.updated_at + 1)

    def commit(self) -> None:
        with database_operation(self.session):
            self.session.commit()
