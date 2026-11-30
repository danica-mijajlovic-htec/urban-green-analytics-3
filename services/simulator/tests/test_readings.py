import json
from dataclasses import replace

import pytest

from simulator.readings import DAY, Model, check_types
from simulator.sensors import DataError, Sensor, SensorType

JULY = 1_719_792_000  # 2024-07-01 00:00 UTC


def of_type(sensors: list[Sensor], name: str) -> Sensor:
    """The first sensor of the given type."""
    return next(s for s in sensors if s.type.name == name)


def test_same_inputs_give_the_same_reading(sensors: list[Sensor]):
    sensor = of_type(sensors, "Temperature")
    assert Model(1).reading(sensor, JULY, JULY + 600) == Model(1).reading(sensor, JULY, JULY + 600)


def test_seed_changes_values_but_not_ids(sensors: list[Sensor]):
    sensor = of_type(sensors, "Temperature")
    a, b = Model(1).reading(sensor, JULY, JULY + 600), Model(2).reading(sensor, JULY, JULY + 600)
    assert a.event_id == b.event_id
    assert a.value != b.value


def test_normal_readings_stay_in_range(all_sensors: list[Sensor]):
    model = Model(1)
    for sensor in all_sensors:
        for t in range(JULY, JULY + DAY, 3 * 3600):
            value = model.reading(sensor, t, t + 600).value
            assert sensor.type.min_value <= value <= sensor.type.max_value, sensor


@pytest.mark.parametrize("name", ["Energy Usage", "Water Usage"])
def test_ten_minute_readings_add_up_to_the_daily_one(sensors: list[Sensor], name: str):
    sensor, model = of_type(sensors, name), Model(1)
    daily = model.reading(sensor, JULY, JULY + DAY).value
    parts = sum(model.reading(sensor, t, t + 600).value for t in range(JULY, JULY + DAY, 600))
    assert parts == pytest.approx(daily, rel=1e-4)


def test_lights_drive_energy_use(sensors: list[Sensor]):
    sensor, model = of_type(sensors, "Energy Usage"), Model(1)
    night = model.reading(sensor, JULY + 2 * 3600, JULY + 2 * 3600 + 600).value
    day = model.reading(sensor, JULY + 12 * 3600, JULY + 12 * 3600 + 600).value
    assert day > 2 * night


def test_out_of_range_readings_follow_the_rate(sensors: list[Sensor]):
    model = Model(1, out_of_range_rate=0.5)
    readings = [
        (sensor, model.reading(sensor, t, t + 600).value)
        for sensor in sensors
        for t in range(JULY, JULY + DAY, 600)
    ]
    outside = [v for s, v in readings if not s.type.min_value <= v <= s.type.max_value]
    assert 0.4 < len(outside) / len(readings) < 0.6


def test_late_delay_follows_the_rate(sensors: list[Sensor]):
    sensor = sensors[0]
    assert Model(1).delay(sensor, JULY) == 0
    delays = {
        Model(1, late_rate=1.0, late_max_minutes=30).delay(sensor, JULY + t) for t in range(100)
    }
    assert min(delays) >= 60 and max(delays) <= 30 * 60


def test_payload_is_the_documented_json(sensors: list[Sensor]):
    reading = Model(1).reading(sensors[0], JULY, JULY + 600)
    assert json.loads(reading.payload()) == {
        "event_id": reading.event_id,
        "serial_number": sensors[0].serial_number,
        "recorded_at": JULY + 600,
        "value": reading.value,
    }
    assert reading.key() == sensors[0].serial_number.encode()


def test_unknown_sensor_type_is_reported(sensors: list[Sensor]):
    odd = replace(sensors[0], type=SensorType("Wind Speed", "m/s", 0, 40))
    with pytest.raises(DataError, match="Wind Speed"):
        check_types([odd])
