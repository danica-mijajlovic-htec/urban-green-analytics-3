from types import SimpleNamespace
from typing import Any


class FakeFarmSensorStore:
    """In-memory stand-in for the farm and sensor repositories."""

    def __init__(self):
        self.cities = {
            1: SimpleNamespace(id=1, name="Berlin", region="Berlin", country="Germany"),
            2: SimpleNamespace(
                id=2, name="Belgrade", region="Central Serbia", country="Serbia"
            ),
        }
        self.infrastructure_types = {
            1: SimpleNamespace(id=1, name="Hydroponic Facility"),
            2: SimpleNamespace(id=2, name="Aeroponic Facility"),
        }
        self.growing_system_types = {
            1: SimpleNamespace(id=1, name="Vertical Farming"),
            2: SimpleNamespace(id=2, name="Tower Farming"),
        }
        self.sensor_types = {
            1: SimpleNamespace(id=1, name="Temperature", unit="°C"),
            2: SimpleNamespace(id=2, name="Humidity", unit="%"),
        }
        self.farms: dict[int, SimpleNamespace] = {}
        self.sensors: dict[int, SimpleNamespace] = {}
        self._next_farm_id = 1
        self._next_sensor_id = 1

    # ----- farms -----

    def list_farms(
        self,
        *,
        farm_scope=None,
        limit,
        offset,
        city_id,
        infrastructure_type_id,
        growing_system_type_id,
        name,
    ):
        rows = [
            f
            for f in self.farms.values()
            if not f.is_deleted and (farm_scope is None or f.id in farm_scope)
        ]
        if city_id is not None:
            rows = [f for f in rows if f.city_id == city_id]
        if infrastructure_type_id is not None:
            rows = [
                f for f in rows if f.infrastructure_type_id == infrastructure_type_id
            ]
        if growing_system_type_id is not None:
            rows = [
                f for f in rows if f.growing_system_type_id == growing_system_type_id
            ]
        if name is not None:
            rows = [f for f in rows if name.lower() in f.name.lower()]
        return rows[offset : offset + limit], len(rows)

    def get_farm(self, farm_id, *, farm_scope=None):
        farm = self.farms.get(farm_id)
        return (
            farm
            if (
                farm
                and not farm.is_deleted
                and (farm_scope is None or farm.id in farm_scope)
            )
            else None
        )

    def find_farm_by_name(self, name):
        return next((f for f in self.farms.values() if f.name == name), None)

    def reference_exists(self, kind, ref_id):
        tables = {
            "city": self.cities,
            "infrastructure_type": self.infrastructure_types,
            "growing_system_type": self.growing_system_types,
        }
        return ref_id in tables[kind]

    def add_farm(self, values: dict[str, Any]):
        farm = SimpleNamespace(id=self._next_farm_id, is_deleted=False, **values)
        self._next_farm_id += 1
        self._attach_farm(farm)
        self.farms[farm.id] = farm
        return farm

    def update_farm(self, farm_id, values: dict[str, Any], *, farm_scope=None):
        farm = self.get_farm(farm_id, farm_scope=farm_scope)
        if farm is None:
            return None
        for field, value in values.items():
            setattr(farm, field, value)
        self._attach_farm(farm)
        return farm

    def soft_delete_farm(self, farm_id, now, *, farm_scope=None):
        farm = self.get_farm(farm_id, farm_scope=farm_scope)
        if farm is None:
            return
        farm.is_deleted = True
        farm.updated_at = now
        for sensor in self.sensors.values():
            if sensor.farm_id == farm_id and not sensor.is_deleted:
                sensor.is_deleted = True
                sensor.updated_at = now

    def _attach_farm(self, farm):
        farm.city = self.cities[farm.city_id]
        farm.infrastructure_type = self.infrastructure_types[
            farm.infrastructure_type_id
        ]
        farm.growing_system_type = self.growing_system_types[
            farm.growing_system_type_id
        ]

    # ----- sensors -----

    def list_sensors(self, *, farm_scope=None, limit, offset, farm_id, sensor_type_id):
        rows = [
            s
            for s in self.sensors.values()
            if not s.is_deleted and (farm_scope is None or s.farm_id in farm_scope)
        ]
        if farm_id is not None:
            rows = [s for s in rows if s.farm_id == farm_id]
        if sensor_type_id is not None:
            rows = [s for s in rows if s.sensor_type_id == sensor_type_id]
        return rows[offset : offset + limit], len(rows)

    def get_sensor(self, sensor_id, *, farm_scope=None):
        sensor = self.sensors.get(sensor_id)
        return (
            sensor
            if (
                sensor
                and not sensor.is_deleted
                and (farm_scope is None or sensor.farm_id in farm_scope)
            )
            else None
        )

    def find_sensor_by_serial(self, serial_number):
        return next(
            (s for s in self.sensors.values() if s.serial_number == serial_number),
            None,
        )

    def farm_exists(self, farm_id):
        return self.get_farm(farm_id) is not None

    def sensor_type_exists(self, sensor_type_id):
        return sensor_type_id in self.sensor_types

    def add_sensor(self, values: dict[str, Any]):
        sensor = SimpleNamespace(id=self._next_sensor_id, is_deleted=False, **values)
        self._next_sensor_id += 1
        sensor.sensor_type = self.sensor_types[sensor.sensor_type_id]
        self.sensors[sensor.id] = sensor
        return sensor

    def update_sensor(self, sensor_id, values: dict[str, Any], *, farm_scope=None):
        sensor = self.get_sensor(sensor_id, farm_scope=farm_scope)
        if sensor is None:
            return None
        for field, value in values.items():
            setattr(sensor, field, value)
        sensor.sensor_type = self.sensor_types[sensor.sensor_type_id]
        return sensor

    def soft_delete_sensor(self, sensor_id, now, *, farm_scope=None):
        sensor = self.get_sensor(sensor_id, farm_scope=farm_scope)
        if sensor is None:
            return
        sensor.is_deleted = True
        sensor.updated_at = now
