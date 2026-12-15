from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.data_access.database_errors import database_operation
from api.data_access.models.farm import Farm
from api.data_access.models.reference import SensorType
from api.data_access.models.sensor import Sensor
from api.errors import ApplicationError, ErrorCode
from api.schemas.sensors import (
    SensorCreate,
    SensorFilters,
    SensorPatch,
    SensorResponse,
)


class SensorRepository:
    """Provide database access for sensor operations."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _select_sensors(self):
        return select(Sensor).options(
            joinedload(Sensor.farm),
            joinedload(Sensor.sensor_type),
        )

    def _find(self, sensor_id: int, for_update: bool = False):
        statement = (
            self._select_sensors()
            .where(Sensor.id == sensor_id)
            .execution_options(populate_existing=True)
        )

        if for_update:
            statement = statement.with_for_update(of=Sensor)

        return self.session.scalars(statement).one_or_none()

    def _require(self, sensor_id: int):
        sensor = self._find(sensor_id, for_update=True)

        if sensor is None:
            raise ApplicationError(
                ErrorCode.RESOURCE_NOT_FOUND,
                "Sensor was not found.",
            )

        return sensor

    def list_sensors(
        self,
        filters: SensorFilters,
    ) -> tuple[list[SensorResponse], int]:
        conditions = []

        if filters.farm_id is not None:
            conditions.append(Sensor.farm_id == filters.farm_id)

        if filters.sensor_type_id is not None:
            conditions.append(Sensor.sensor_type_id == filters.sensor_type_id)

        if filters.serial_number is not None:
            conditions.append(
                Sensor.serial_number.icontains(
                    filters.serial_number,
                    autoescape=True,
                )
            )

        with database_operation(self.session):
            count_statement = select(func.count(Sensor.id)).where(*conditions)

            total = self.session.execute(count_statement).scalar_one()

            statement = (
                self._select_sensors()
                .where(*conditions)
                .order_by(Sensor.id)
                .limit(filters.limit)
                .offset(filters.offset)
            )

            sensors = self.session.scalars(statement).all()

            items = [SensorResponse.model_validate(sensor) for sensor in sensors]

            return items, total

    def get_sensor(
        self,
        sensor_id: int,
        for_update: bool = False,
    ) -> SensorResponse | None:
        with database_operation(self.session):
            sensor = self._find(sensor_id, for_update)

            if sensor is None:
                return None

            return SensorResponse.model_validate(sensor)

    def farm_exists(self, farm_id: int) -> bool:
        """Check and lock an active farm until transaction end."""
        with database_operation(self.session):
            statement = (
                select(Farm.id).where(Farm.id == farm_id).with_for_update(of=Farm)
            )

            return self.session.scalars(statement).one_or_none() is not None

    def sensor_type_exists(self, sensor_type_id: int) -> bool:
        """Check whether a sensor type is active."""
        with database_operation(self.session):
            statement = select(SensorType.id).where(SensorType.id == sensor_type_id)

            return self.session.scalars(statement).one_or_none() is not None

    def create_sensor(
        self,
        data: SensorCreate,
        now: int,
    ) -> SensorResponse:
        with database_operation(self.session):
            sensor = Sensor(
                **data.model_dump(),
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )

            self.session.add(sensor)
            self.session.flush()

            result = SensorResponse.model_validate(self._require(sensor.id))

            self.session.commit()

            return result

    def update_sensor(
        self,
        sensor_id: int,
        data: SensorPatch,
        now: int,
    ) -> SensorResponse:
        with database_operation(self.session):
            sensor = self._require(sensor_id)

            for field, value in data.model_dump(exclude_unset=True).items():
                setattr(sensor, field, value)

            sensor.updated_at = max(now, sensor.updated_at + 1)

            self.session.flush()

            result = SensorResponse.model_validate(self._require(sensor_id))

            self.session.commit()

            return result

    def delete_sensor(self, sensor_id: int, now: int) -> None:
        with database_operation(self.session):
            sensor = self._require(sensor_id)

            sensor.is_deleted = True
            sensor.updated_at = max(now, sensor.updated_at + 1)

            self.session.commit()
