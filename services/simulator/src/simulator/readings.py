"""What each sensor reports for a stretch of time, including the deliberate faults.

Every value is a function of the seed, the sensor and the time, so the same reading comes out
the same however often it's generated. Climate sensors report the average condition since
their previous reading. Energy and water sensors report what was used since their previous
reading, which makes a day of 10-minute readings add up to one daily reading.
"""

import hashlib
import json
import math
import random
import uuid
from dataclasses import dataclass

from simulator.sensors import DataError, Sensor

DAY = 86_400
YEAR = 365.25 * DAY
TREND_ORIGIN = 1_577_836_800  # 2020-01-01 UTC, where the water efficiency trend starts
LIGHTS_ON, LIGHTS_OFF = 5 * 3600, 21 * 3600  # seconds into the UTC day
SUMMER_PEAK = 200  # day of the year when cooling and evaporation peak, mid-July
FAULT_MARGIN = 0.02  # normal values stay this share of the range away from its ends
EVENT_IDS = uuid.UUID("5c1f7a0e-3b52-4d1c-9a57-6f0e2b8c4d19")


@dataclass(frozen=True)
class Climate:
    """A climate sensor's level with the lights off and on, in the type's unit."""

    dark: float
    lit: float
    summer: float  # added at the height of summer, subtracted in winter
    day_sd: float  # how much one day differs from the next
    reading_sd: float
    farm_sd: float  # how far one farm's setpoint sits from another's
    drift: float = 0.0  # slow swing between nutrient top-ups, for pH


CLIMATE = {
    "Temperature": Climate(19.6, 22.6, 0.9, 0.3, 0.2, 0.4),
    "Humidity": Climate(63.0, 58.0, 2.0, 1.2, 1.0, 1.5),
    "Light Intensity": Climate(240.0, 590.0, 0.0, 8.0, 12.0, 40.0),
    "CO2 Concentration": Climate(520.0, 950.0, 0.0, 25.0, 30.0, 40.0),
    "pH Level": Climate(6.0, 6.0, 0.0, 0.03, 0.03, 0.08, drift=0.15),
}


@dataclass(frozen=True)
class Usage:
    """A consumption sensor: yearly use per square meter, and how it moves."""

    per_sq_m_year: float
    lit: float  # rate with the lights on and off, relative to the daily average
    dark: float
    summer: float  # share added at the height of summer
    yearly_change: float  # compounding change per year since TREND_ORIGIN
    day_sd: float


USAGE = {
    "Energy Usage": Usage(650.0, 1.3, 0.4, 0.08, 0.0, 0.04),
    "Water Usage": Usage(850.0, 1.15, 0.7, 0.12, -0.015, 0.05),
}
# Vertical farms light more growing layers per square meter of floor.
SYSTEM_ENERGY = {"Vertical Farming": 1.25, "Tower Farming": 1.0, "Flat Bed Farming": 0.8}
# Aeroponics mists the roots instead of flowing solution past them.
INFRASTRUCTURE_WATER = {"Aeroponic Facility": 0.75, "Hydroponic Facility": 1.0}


@dataclass(frozen=True)
class Reading:
    """One message on the topic."""

    event_id: str
    serial_number: str
    recorded_at: int  # epoch seconds, UTC
    value: float

    def key(self) -> bytes:
        """The message key: the serial number, so a sensor's readings share a partition."""
        return self.serial_number.encode()

    def payload(self) -> bytes:
        """The message value, as compact JSON."""
        return json.dumps(
            {
                "event_id": self.event_id,
                "serial_number": self.serial_number,
                "recorded_at": self.recorded_at,
                "value": self.value,
            },
            separators=(",", ":"),
        ).encode()


def event_id(serial_number: str, recorded_at: int) -> str:
    """A stable id per sensor and time, so a re-sent reading is recognisably the same one."""
    return str(uuid.uuid5(EVENT_IDS, f"{serial_number}:{recorded_at}"))


def check_types(sensors: list[Sensor]) -> None:
    """Fail early if the export has a sensor or farm type that no model covers."""
    unknown = {s.type.name for s in sensors} - CLIMATE.keys() - USAGE.keys()
    if unknown:
        raise DataError(f"No model for sensor types: {', '.join(sorted(unknown))}")
    systems = {s.farm.growing_system for s in sensors} - SYSTEM_ENERGY.keys()
    infrastructure = {s.farm.infrastructure for s in sensors} - INFRASTRUCTURE_WATER.keys()
    if systems or infrastructure:
        raise DataError(f"No model for farm types: {', '.join(sorted(systems | infrastructure))}")


def _rng(*parts: object) -> random.Random:
    """A random generator that depends only on `parts`, never on call order."""
    digest = hashlib.blake2b(repr(parts).encode(), digest_size=8).digest()
    return random.Random(int.from_bytes(digest))


def _summer(t: float) -> float:
    """1 at the height of summer, -1 in midwinter."""
    day_of_year = ((t - TREND_ORIGIN) / DAY) % 365.25
    return math.cos(2 * math.pi * (day_of_year - SUMMER_PEAK) / 365.25)


def _lit_seconds(start: int, end: int) -> int:
    """How many seconds between `start` and `end` the grow lights are on."""
    total, day = 0, start // DAY
    while day * DAY < end:
        on, off = day * DAY + LIGHTS_ON, day * DAY + LIGHTS_OFF
        total += max(0, min(end, off) - max(start, on))
        day += 1
    return total


class Model:
    """Turns a sensor and a stretch of time into a reading."""

    def __init__(
        self,
        seed: int,
        out_of_range_rate: float = 0.0,
        late_rate: float = 0.0,
        late_max_minutes: int = 120,
    ):
        self.seed = seed
        self.out_of_range_rate = out_of_range_rate
        self.late_rate = late_rate
        self.late_max_minutes = late_max_minutes

    def reading(self, sensor: Sensor, prev: int, t: int) -> Reading:
        """What `sensor` reports at `t` for the time since its previous reading at `prev`."""
        if sensor.type.name in USAGE:
            value = round(self._usage(sensor, prev, t), 3)
        else:
            value = round(self._climate(sensor, prev, t), 2)
        fault = _rng(self.seed, sensor.serial_number, t, "fault")
        if fault.random() < self.out_of_range_rate:
            value = self._out_of_range(sensor, fault)
        return Reading(event_id(sensor.serial_number, t), sensor.serial_number, t, value)

    def delay(self, sensor: Sensor, t: int) -> int:
        """Seconds a live reading is held back before it's sent, usually 0."""
        late = _rng(self.seed, sensor.serial_number, t, "late")
        if late.random() >= self.late_rate:
            return 0
        return late.randint(1, self.late_max_minutes) * 60

    def _climate(self, sensor: Sensor, prev: int, t: int) -> float:
        """The average condition over the interval, kept inside the type's normal range."""
        c, kind = CLIMATE[sensor.type.name], sensor.type
        lit = _lit_seconds(prev, t) / (t - prev)
        value = c.dark + (c.lit - c.dark) * lit + c.summer * _summer(t)
        value += _rng(self.seed, sensor.serial_number, "farm").gauss(0, c.farm_sd)
        value += _rng(self.seed, sensor.serial_number, (t - 1) // DAY).gauss(0, c.day_sd)
        value += _rng(self.seed, sensor.serial_number, t).gauss(0, c.reading_sd)
        if c.drift:
            phase = _rng(self.seed, sensor.serial_number, "drift").uniform(0, 2 * math.pi)
            value += c.drift * math.sin(2 * math.pi * t / (9 * DAY) + phase)
        margin = FAULT_MARGIN * (kind.max_value - kind.min_value)
        return min(max(value, kind.min_value + margin), kind.max_value - margin)

    def _usage(self, sensor: Sensor, prev: int, t: int) -> float:
        """What the farm used over the interval, summed a day at a time."""
        u, farm = USAGE[sensor.type.name], sensor.farm
        factor = (
            SYSTEM_ENERGY[farm.growing_system]
            if sensor.type.name == "Energy Usage"
            else INFRASTRUCTURE_WATER[farm.infrastructure]
        )
        per_second = u.per_sq_m_year * farm.floor_area_sq_m * factor / YEAR
        total, start = 0.0, prev
        while start < t:
            day = start // DAY
            end = min(t, (day + 1) * DAY)
            middle = day * DAY + DAY / 2
            years = (middle - TREND_ORIGIN) / YEAR
            day_rng = _rng(self.seed, sensor.serial_number, day)
            day_factor = (
                (1 + u.summer * _summer(middle))
                * (1 + u.yearly_change) ** years
                * min(max(day_rng.gauss(1, u.day_sd), 0.85), 1.15)
            )
            lit = _lit_seconds(start, end)
            dark = end - start - lit
            total += per_second * day_factor * (lit * u.lit + dark * u.dark)
            start = end
        return total

    def _out_of_range(self, sensor: Sensor, rng: random.Random) -> float:
        """A value outside the type's normal range, as a faulty sensor would send."""
        kind = sensor.type
        span = kind.max_value - kind.min_value
        if sensor.type.name in USAGE:
            # A meter that dropped out, or a glitch far above anything possible.
            return 0.0 if rng.random() < 0.5 else round(kind.max_value * rng.uniform(2, 10), 3)
        if rng.random() < 0.5:
            return round(kind.min_value - rng.uniform(0.05, 0.5) * span, 2)
        return round(kind.max_value + rng.uniform(0.05, 0.5) * span, 2)
