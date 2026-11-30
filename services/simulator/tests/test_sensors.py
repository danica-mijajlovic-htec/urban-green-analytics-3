from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from simulator.sensors import DataError, Sensor, first_harvest_day, load_sensors


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_every_farm_has_one_sensor_of_each_type(all_sensors: list[Sensor]):
    per_farm = Counter(s.farm.name for s in all_sensors)
    types = {s.type.name for s in all_sensors}
    assert len(types) == 7
    assert set(per_farm.values()) == {7}
    assert all(s.type.min_value < s.type.max_value for s in all_sensors)


def test_first_harvest_day_is_the_earliest_not_the_first_row(tmp_path: Path):
    write(
        tmp_path / "harvests_export.csv",
        "farm_name,harvested_at\nA,2021-03-04T05:00:00Z\nA,2020-02-01T17:45:00Z\n",
    )
    assert first_harvest_day(tmp_path) == date(2020, 2, 1)


def test_missing_file_is_reported(tmp_path: Path):
    with pytest.raises(DataError, match="not found"):
        load_sensors(tmp_path)


def test_sensor_on_an_unknown_farm_is_reported(tmp_path: Path):
    write(
        tmp_path / "reference_values.csv",
        "reference_type,value,description,unit,normal_min,normal_max\n"
        "sensor_type,Temperature,,°C,18,25\n",
    )
    write(
        tmp_path / "farms_export.csv",
        "farm_name,floor_area_sq_m,growing_system_type,infrastructure_type\n"
        "UG Farm 001,1000,Vertical Farming,Aeroponic Facility\n",
    )
    write(
        tmp_path / "sensors_export.csv",
        "farm_name,serial_number,sensor_type\nUG Farm 999,UG-999-1-000000,Temperature\n",
    )
    with pytest.raises(DataError, match="UG-999-1-000000"):
        load_sensors(tmp_path)
