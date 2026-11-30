"""The farms and sensors to simulate, read from the seed export in data/."""

import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path


class DataError(Exception):
    """The data folder is missing a file or has something the simulator can't use."""


@dataclass(frozen=True)
class SensorType:
    """A kind of sensor and its normal range, from reference_values.csv."""

    name: str
    unit: str
    min_value: float
    max_value: float


@dataclass(frozen=True)
class Farm:
    """The farm attributes that drive energy and water use."""

    name: str
    floor_area_sq_m: int
    growing_system: str
    infrastructure: str


@dataclass(frozen=True)
class Sensor:
    """One physical sensor."""

    serial_number: str
    farm: Farm
    type: SensorType


def _rows(path: Path) -> list[dict[str, str]]:
    """Read a CSV file into dicts, with a clear error if it's missing."""
    if not path.is_file():
        raise DataError(f"{path} not found. Is the data folder mounted?")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_sensors(data_dir: Path) -> list[Sensor]:
    """Every sensor in the export, with its farm and type."""
    types = {
        row["value"]: SensorType(
            row["value"], row["unit"], float(row["normal_min"]), float(row["normal_max"])
        )
        for row in _rows(data_dir / "reference_values.csv")
        if row["reference_type"] == "sensor_type"
    }
    farms = {
        row["farm_name"]: Farm(
            row["farm_name"],
            int(row["floor_area_sq_m"]),
            row["growing_system_type"],
            row["infrastructure_type"],
        )
        for row in _rows(data_dir / "farms_export.csv")
    }
    sensors = []
    for row in _rows(data_dir / "sensors_export.csv"):
        farm, kind = farms.get(row["farm_name"]), types.get(row["sensor_type"])
        if farm is None or kind is None:
            raise DataError(
                f"Sensor {row['serial_number']} refers to an unknown farm or sensor type."
            )
        sensors.append(Sensor(row["serial_number"], farm, kind))
    if not sensors:
        raise DataError(f"No sensors in {data_dir / 'sensors_export.csv'}.")
    return sensors


def first_harvest_day(data_dir: Path) -> date:
    """The day of the earliest harvest in the export, where the reading history starts."""
    rows = _rows(data_dir / "harvests_export.csv")
    if not rows:
        raise DataError("The harvest export is empty, so there's no history start.")
    first = min(row["harvested_at"] for row in rows)
    return datetime.fromisoformat(first).date()
