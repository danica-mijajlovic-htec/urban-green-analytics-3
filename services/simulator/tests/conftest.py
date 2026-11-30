"""Shared fixtures: the real seed export and a few of its sensors."""

from pathlib import Path

import pytest

from simulator.sensors import Sensor, load_sensors

DATA = Path(__file__).resolve().parents[3] / "data"


@pytest.fixture(scope="session")
def all_sensors() -> list[Sensor]:
    """Every sensor in the repository's data/ folder."""
    return load_sensors(DATA)


@pytest.fixture
def sensors(all_sensors: list[Sensor]) -> list[Sensor]:
    """The sensors of the first two farms, enough for the runner tests to stay fast."""
    farms = list(dict.fromkeys(s.farm.name for s in all_sensors))[:2]
    return [s for s in all_sensors if s.farm.name in farms]
