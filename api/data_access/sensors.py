from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from api.data_access.database_errors import database_operation
from api.data_access.models.farm import Farm
from api.data_access.models.reference import SensorType
from api.data_access.models.sensor import Sensor
from api.errors import ApplicationError, ErrorCode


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
        *,
        limit: int,
        offset: int,
        farm_id: int | None = None,
        sensor_type_id: int | None = None,
        serial_number: str | None = None,
    ) -> tuple[list[Sensor], int]:
        conditions = []

        if farm_id is not None:
            conditions.append(Sensor.farm_id == farm_id)

        if sensor_type_id is not None:
            conditions.append(Sensor.sensor_type_id == sensor_type_id)

        if serial_number is not None:
            conditions.append(
                Sensor.serial_number.icontains(
                    serial_number,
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
                .limit(limit)
                .offset(offset)
            )

            sensors = list(self.session.scalars(statement).all())

            return sensors, total

    def get_sensor(
        self,
        sensor_id: int,
        for_update: bool = False,
    ) -> Sensor | None:
        with database_operation(self.session):
            return self._find(sensor_id, for_update)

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
        data: dict[str, object],
        now: int,
    ) -> Sensor:
        with database_operation(self.session):
            sensor = Sensor(
                **data,
                created_at=now,
                updated_at=now,
                is_deleted=False,
            )

            self.session.add(sensor)
            self.session.flush()

            return self._require(sensor.id)

    def update_sensor(
        self,
        sensor_id: int,
        changes: dict[str, object],
        now: int,
    ) -> Sensor:
        with database_operation(self.session):
            sensor = self._require(sensor_id)

            for field, value in changes.items():
                setattr(sensor, field, value)

            sensor.updated_at = max(now, sensor.updated_at + 1)

            self.session.flush()

            return self._require(sensor_id)

    def delete_sensor(self, sensor_id: int, now: int) -> None:
        with database_operation(self.session):
            sensor = self._require(sensor_id)

            sensor.is_deleted = True
            sensor.updated_at = max(now, sensor.updated_at + 1)

    def commit(self) -> None:
        with database_operation(self.session):
            self.session.commit()
