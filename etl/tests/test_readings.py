import json
from datetime import date, datetime, timezone

import pytest
from readings import parse_messages, rejected_messages, valid_readings

GOOD = {
    "event_id": "e6f934c3-9ed3-5df7-bda2-1d220284c680",
    "serial_number": "UG-001-2-D8B993",
    "recorded_at": 1577923200,
    "value": 58.09,
}
ARRIVED = datetime(2026, 10, 2, 8, 0, tzinfo=timezone.utc)
KAFKA_COLUMNS = (
    "value binary, topic string, partition int, offset long, timestamp timestamp"
)


def parse(spark, *values):
    rows = [
        (value.encode(), "sensor-readings", 2, offset, ARRIVED)
        for offset, value in enumerate(values)
    ]
    return parse_messages(spark.createDataFrame(rows, KAFKA_COLUMNS))


def test_good_message_becomes_a_reading(spark):
    text = json.dumps(GOOD)
    row = valid_readings(parse(spark, text)).first()

    assert {name: row[name] for name in GOOD} == GOOD
    assert (row["topic"], row["partition"], row["offset"]) == ("sensor-readings", 2, 0)
    assert bytes(row["payload"]) == text.encode()
    assert row["recorded_date"] == date(2020, 1, 2)


def test_day_is_taken_in_utc(spark):
    late = GOOD | {"recorded_at": 1577921400}  # 2020-01-01 23:30 UTC
    row = valid_readings(parse(spark, json.dumps(late))).first()
    assert row["recorded_date"] == date(2020, 1, 1)


def test_out_of_range_value_is_kept(spark):
    odd = GOOD | {"value": -9999.0}
    row = valid_readings(parse(spark, json.dumps(odd))).first()
    assert row["value"] == -9999.0


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("not json", "invalid JSON or type"),
        (json.dumps(GOOD)[:40], "invalid JSON or type"),
        (json.dumps(GOOD | {"value": "abc"}), "invalid JSON or type"),
        ("{}", "missing: event_id, serial_number, recorded_at, value"),
        ("", "missing: event_id, serial_number, recorded_at, value"),
        (json.dumps(GOOD | {"value": None}), "missing: value"),
        (json.dumps(GOOD | {"event_id": "x"}), "invalid event_id"),
        (json.dumps(GOOD | {"recorded_at": -1}), "invalid recorded_at"),
        (json.dumps(GOOD | {"recorded_at": 10**18}), "invalid recorded_at"),
    ],
)
def test_bad_message_is_rejected_with_a_reason(spark, text, error):
    parsed = parse(spark, text, json.dumps(GOOD))

    row = rejected_messages(parsed).collect()
    assert [r["error"] for r in row] == [error]
    assert bytes(row[0]["payload"]) == text.encode()
    assert row[0]["kafka_date"] == date(2026, 10, 2)
    assert valid_readings(parsed).count() == 1
