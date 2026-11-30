import pytest
from pydantic import ValidationError

from simulator.settings import Settings


def test_runs_with_nothing_set():
    settings = Settings()
    assert settings.kafka_bootstrap_servers == "kafka:9092"
    assert settings.interval_minutes == 10
    assert settings.history_start is None


def test_reads_only_prefixed_variables(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SIMULATOR_KAFKA_BOOTSTRAP_SERVERS", "broker:29092")
    monkeypatch.setenv("SIMULATOR_INTERVAL_MINUTES", "5")
    monkeypatch.setenv("KAFKA_TOPIC", "someone-elses-topic")
    settings = Settings()
    assert settings.kafka_bootstrap_servers == "broker:29092"
    assert settings.interval_minutes == 5
    assert settings.kafka_topic == "sensor-readings"


@pytest.mark.parametrize(
    ("name", "value"),
    [("INTERVAL_MINUTES", "0"), ("LATE_RATE", "1.5"), ("LOG_LEVEL", "LOUD")],
)
def test_invalid_values_are_refused(monkeypatch: pytest.MonkeyPatch, name: str, value: str):
    monkeypatch.setenv(f"SIMULATOR_{name}", value)
    with pytest.raises(ValidationError):
        Settings()
