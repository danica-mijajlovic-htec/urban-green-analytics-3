import datetime as dt
import json

import pytest
from parsing import from_kafka, parse_messages, to_quarantine, to_readings

SENT_AT = dt.datetime(2026, 1, 1, 23, 30, tzinfo=dt.timezone.utc)
GOOD = {
    "event_id": "e6f934c3-9ed3-5df7-bda2-1d220284c680",
    "serial_number": "UG-001-2-D8B993",
    "recorded_at": 1577923200,
    "value": 58.09,
}


def message(**changes):
    return json.dumps(GOOD | changes)


def without(field):
    return json.dumps({name: value for name, value in GOOD.items() if name != field})


def records(spark, *texts):
    rows = [
        (None if text is None else bytearray(text.encode()), "t", 0, i, SENT_AT)
        for i, text in enumerate(texts)
    ]
    schema = (
        "value binary, topic string, partition int, offset long, timestamp timestamp"
    )
    return spark.createDataFrame(rows, schema)


def parse(spark, *texts):
    return parse_messages(from_kafka(records(spark, *texts)))


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (None, "invalid_json"),
        ("hello", "invalid_json"),
        (message()[:-1], "invalid_json"),
        (f"[{message()}]", "invalid_json"),
        (f"{message()} junk", "invalid_json"),
        (f"{message()}]{{}}", "invalid_json"),
        (message(value=float("nan")), "invalid_json"),
        (without("event_id"), "invalid_event_id"),
        (without("serial_number"), "invalid_serial_number"),
        (without("recorded_at"), "invalid_recorded_at"),
        (without("value"), "invalid_value"),
        (message(event_id="abc"), "invalid_event_id"),
        (message(serial_number="  "), "invalid_serial_number"),
        (message(serial_number=12), "invalid_serial_number"),
        (message(recorded_at=0), "invalid_recorded_at"),
        (message(recorded_at=1577923200.5), "invalid_recorded_at"),
        (message(recorded_at=1577923200000), "invalid_recorded_at"),
        (message(recorded_at="1577923200"), "invalid_recorded_at"),
        (message(value=None), "invalid_value"),
        (message(value="58"), "invalid_value"),
    ],
)
def test_broken_message_is_quarantined_with_reason(spark, text, reason):
    parsed = parse(spark, text)

    assert to_readings(parsed).count() == 0
    assert to_quarantine(parsed).first()["error_reason"] == reason


def test_reading_keeps_fields_types_and_origin(spark):
    readings = to_readings(parse(spark, message()))

    assert dict(readings.dtypes) == {
        "event_id": "string",
        "serial_number": "string",
        "recorded_at": "bigint",
        "value": "double",
        "payload": "binary",
        "topic": "string",
        "partition": "int",
        "offset": "bigint",
        "kafka_timestamp": "timestamp",
        "recorded_date": "date",
    }
    row = readings.first()
    assert {name: row[name] for name in GOOD} == GOOD
    assert (row["topic"], row["partition"], row["offset"]) == ("t", 0, 0)


def test_quarantined_message_keeps_bytes_and_origin(spark):
    row = to_quarantine(parse(spark, "hello")).first()

    assert row["payload"] == bytearray(b"hello")
    assert (row["topic"], row["partition"], row["offset"]) == ("t", 0, 0)
    assert row["kafka_date"] == dt.date(2026, 1, 1)


@pytest.mark.parametrize(
    "text",
    [json.dumps(GOOD, indent=2) + "\n", message(unit="%")],
)
def test_harmless_differences_are_accepted(spark, text):
    assert to_readings(parse(spark, text)).count() == 1


def test_out_of_range_value_is_kept_unchanged(spark):
    text = message(value=1e9)

    row = to_readings(parse(spark, text)).first()

    assert row["value"] == 1e9
    assert row["payload"] == bytearray(text.encode())


def test_reading_is_dated_by_recorded_at_in_utc(spark):
    # 2020-01-02 23:30 UTC, already the next day in Belgrade.
    row = to_readings(parse(spark, message(recorded_at=1578007800))).first()
    assert row["recorded_date"] == dt.date(2020, 1, 2)
