from datetime import datetime

import pytest
from pyspark.sql import SparkSession
from transforms import parse, quarantined_messages, valid_readings

EVENT_ID = "5c1f7a0e-3b52-4d1c-9a57-6f0e2b8c4d19"


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()


def message(recorded_at, value="-999"):
    return (
        f'{{"event_id":"{EVENT_ID}","serial_number":"SN-1",'
        f'"recorded_at":{recorded_at},"value":{value}}}'
    )


def test_splits_valid_and_quarantined(spark):
    payloads = [
        message(1_700_000_000),
        message(1_700_000_000, value='"high"'),
        message(1_700_000_000_000),
        "not json",
    ]
    rows = [
        (bytearray(p.encode()), datetime(2026, 1, 1), "sensor-readings", 0, i)
        for i, p in enumerate(payloads)
    ]
    parsed = parse(
        spark.createDataFrame(
            rows,
            "value binary, timestamp timestamp, topic string, "
            "partition int, offset long",
        )
    )

    assert [r.value for r in valid_readings(parsed).collect()] == [-999.0]
    reasons = quarantined_messages(parsed).orderBy("offset").collect()
    assert [r.error_reason for r in reasons] == [
        "missing_or_wrong_type_field",
        "invalid_recorded_at",
        "invalid_json",
    ]
