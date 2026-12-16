from typing import Literal

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from api.data_access.database_errors import database_operation
from api.data_access.models.farm import Farm
from api.data_access.models.reference import (
    City,
    GrowingSystemType,
    InfrastructureType,
)
from api.data_access.models.sensor import Sensor
from api.errors import ApplicationError, ErrorCode

ReferenceKind = Literal[
    "city",
    "infrastructure_type",
    "growing_system_type",
]


class FarmRepository:
    """Provide database access for farm operations."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _select_farms(self):
        return select(Farm).options(
            joinedload(Farm.city),
            joinedload(Farm.infrastructure_type),
            joinedload(Farm.growing_system_type),
        )

    def _find(self, farm_id: int, for_update: bool = False):
        statement = (
            self._select_farms()
            .where(Farm.id == farm_id)
            .execution_options(populate_existing=True)
        )

        if for_update:
            statement = statement.with_for_update(of=Farm)

        return self.session.scalars(statement).one_or_none()

    def _require(self, farm_id: int):
        farm = self._find(farm_id, for_update=True)

        if farm is None:
            raise ApplicationError(
                ErrorCode.RESOURCE_NOT_FOUND,
                "Farm was not found.",
            )

        return farm

    def list_farms(
        self,
        *,
        limit: int,
        offset: int,
        name: str | None = None,
        city_id: int | None = None,
        infrastructure_type_id: int | None = None,
        growing_system_type_id: int | None = None,
    ) -> tuple[list[Farm], int]:
        conditions = []

        if name is not None:
            conditions.append(Farm.name.icontains(name, autoescape=True))

        if city_id is not None:
            conditions.append(Farm.city_id == city_id)

        if infrastructure_type_id is not None:
            conditions.append(Farm.infrastructure_type_id == infrastructure_type_id)

        if growing_system_type_id is not None:
            conditions.append(Farm.growing_system_type_id == growing_system_type_id)

        with database_operation(self.session):
            count_statement = select(func.count(Farm.id)).where(*conditions)

            total = self.session.execute(count_statement).scalar_one()

            statement = (
                self._select_farms()
                .where(*conditions)
                .order_by(Farm.id)
                .limit(limit)
                .offset(offset)
            )

            farms = list(self.session.scalars(statement).all())

            return farms, total

    def get_farm(
        self,
        farm_id: int,
        for_update: bool = False,
    ) -> Farm | None:
        with database_operation(self.session):
            return self._find(farm_id, for_update)

    def reference_exists(
        self,
        kind: ReferenceKind,
        reference_id: int,
    ) -> bool:
        models = {
            "city": City,
            "infrastructure_type": InfrastructureType,
            "growing_system_type": GrowingSystemType,
        }

        model = models[kind]

        with database_operation(self.session):
            statement = select(model.id).where(model.id == reference_id)

            return self.session.scalars(statement).one_or_none() is not None

    def create_farm(
        self,
        data: dict[str, object],
        now: int,
    ) -> Farm:
        with database_operation(self.session):
            farm = Farm(
                **data,
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )

            self.session.add(farm)
            self.session.flush()

            return self._require(farm.id)

    def update_farm(
        self,
        farm_id: int,
        changes: dict[str, object],
        now: int,
    ) -> Farm:
        with database_operation(self.session):
            farm = self._require(farm_id)

            for field, value in changes.items():
                setattr(farm, field, value)

            farm.updated_at = max(now, farm.updated_at + 1)

            self.session.flush()

            return self._require(farm_id)

    def farm_has_sensors(self, farm_id: int) -> bool:
        with database_operation(self.session):
            statement = select(Sensor.id).where(Sensor.farm_id == farm_id).limit(1)

            return self.session.scalars(statement).one_or_none() is not None

    def farm_has_user_permissions(self, farm_id: int) -> bool:
        with database_operation(self.session):
            statement = text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM user_permissions
                    WHERE farm_id = :farm_id
                      AND is_deleted = false
                )
                """
            )

            return self.session.execute(
                statement,
                {"farm_id": farm_id},
            ).scalar_one()

    def delete_farm(self, farm_id: int, now: int) -> None:
        with database_operation(self.session):
            farm = self._require(farm_id)

            farm.is_deleted = True
            farm.updated_at = max(now, farm.updated_at + 1)

    def commit(self) -> None:
        with database_operation(self.session):
            self.session.commit()
