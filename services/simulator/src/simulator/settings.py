"""Settings, all read from SIMULATOR_* environment variables."""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting has a default, so the simulator runs with none set."""

    model_config = SettingsConfigDict(env_prefix="SIMULATOR_")

    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic: str = "sensor-readings"
    interval_minutes: int = Field(10, ge=1, le=1440)
    # Defaults to the day of the first harvest in the export, so the reading history covers
    # the same span as the harvest log.
    history_start: date | None = None
    data_dir: Path = Path("/data")
    seed: int = 20200101
    out_of_range_rate: float = Field(0.002, ge=0, le=1)
    late_rate: float = Field(0.01, ge=0, le=1)
    late_max_minutes: int = Field(120, ge=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
