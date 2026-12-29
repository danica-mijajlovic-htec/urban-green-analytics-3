import os
from dataclasses import dataclass, field

RAW_PATH = "s3a://urban-green-lake/raw/kafka/sensor_readings"

QUARANTINE_PATH = "s3a://urban-green-lake/quarantine/kafka/sensor_readings"

CHECKPOINT_PATH = "s3a://urban-green-control/checkpoints/sensor_readings"

STAGING_PATH = "s3a://urban-green-control/staging/sensor_readings"


@dataclass(frozen=True)
class StreamingConfig:
    kafka_bootstrap_servers: str = field(
        default_factory=lambda: os.getenv(
            "STREAMING_KAFKA_BOOTSTRAP_SERVERS",
            "kafka:9092",
        )
    )
    kafka_topic: str = field(
        default_factory=lambda: os.getenv(
            "STREAMING_KAFKA_TOPIC",
            "sensor-readings",
        )
    )
    max_offsets_per_trigger: int = field(
        default_factory=lambda: int(
            os.getenv("STREAMING_MAX_OFFSETS_PER_TRIGGER", "100000")
        )
    )
    trigger_interval: str = field(
        default_factory=lambda: os.getenv(
            "STREAMING_TRIGGER_INTERVAL",
            "5 minutes",
        )
    )

    def __post_init__(self) -> None:
        if self.max_offsets_per_trigger <= 0:
            raise ValueError("max_offsets_per_trigger must be positive")
