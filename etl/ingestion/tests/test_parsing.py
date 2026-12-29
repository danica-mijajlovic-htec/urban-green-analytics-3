import json
import uuid
from datetime import date, datetime, timezone

from pyspark.sql import DataFrame, SparkSession

from etl.ingestion.parsing import (
    classify_readings,
    is_valid_event_id,
    parse_readings,
    shape_quarantine,
    shape_readings,
)

NAMESPACE = uuid.UUID("5c1f7a0e-3b52-4d1c-9a57-6f0e2b8c4d19")

RECORDED_AT = int(datetime(2026, 12, 28, 23, 30, tzinfo=timezone.utc).timestamp())

KAFKA_TIMESTAMP = datetime(2026, 12, 29, 1, 15, tzinfo=timezone.utc)

KAFKA_SCHEMA = (
    "value BINARY, timestamp TIMESTAMP, topic STRING, partition INT, offset LONG"
)


def reading_payload(
    serial_number: str = "SENSOR-001",
    recorded_at: int = RECORDED_AT,
    value: float = 24.5,
) -> dict:
    return {
        "event_id": str(uuid.uuid5(NAMESPACE, f"{serial_number}:{recorded_at}")),
        "serial_number": serial_number,
        "recorded_at": recorded_at,
        "value": value,
    }


def kafka_frame(
    spark: SparkSession,
    payloads: list[bytes | None],
) -> DataFrame:
    rows = [
        (
            payload,
            KAFKA_TIMESTAMP,
            "sensor-readings",
            2,
            offset,
        )
        for offset, payload in enumerate(payloads)
    ]

    return spark.createDataFrame(rows, schema=KAFKA_SCHEMA)


def encode(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


def test_valid_reading_preserves_all_fields(
    spark: SparkSession,
) -> None:
    reading = reading_payload()
    payload = encode(reading)

    messages = kafka_frame(spark, [payload])

    classified = classify_readings(parse_readings(messages))
    rows = shape_readings(classified).collect()

    assert len(rows) == 1

    row = rows[0]

    assert row.event_id == reading["event_id"]
    assert row.serial_number == reading["serial_number"]
    assert row.recorded_at == RECORDED_AT
    assert row.value == 24.5
    assert bytes(row.payload) == payload
    assert row.topic == "sensor-readings"
    assert row.partition == 2
    assert row.offset == 0
    assert row.recorded_date == date(2026, 12, 28)

    assert shape_quarantine(classified).count() == 0


def test_out_of_range_values_are_preserved(
    spark: SparkSession,
) -> None:
    values = [-100.0, 150.0, 0.0, 999999.0]

    payloads = [encode(reading_payload(value=value)) for value in values]

    classified = classify_readings(parse_readings(kafka_frame(spark, payloads)))

    rows = shape_readings(classified).collect()

    assert len(rows) == len(values)
    assert sorted(row.value for row in rows) == sorted(values)
    assert shape_quarantine(classified).count() == 0


def test_invalid_messages_are_quarantined(
    spark: SparkSession,
) -> None:
    missing_recorded_at = reading_payload()
    del missing_recorded_at["recorded_at"]

    missing_value = reading_payload()
    del missing_value["value"]

    missing_serial = reading_payload()
    del missing_serial["serial_number"]

    wrong_type = reading_payload()
    wrong_type["value"] = "not-a-number"

    wrong_serial_type = reading_payload(serial_number="123")
    wrong_serial_type["serial_number"] = 123

    invalid_id = reading_payload()
    invalid_id["event_id"] = "invalid-uuid"

    payloads = [
        b'{"serial_number":',
        encode(missing_recorded_at),
        encode(missing_value),
        encode(missing_serial),
        encode(wrong_type),
        encode(wrong_serial_type),
        encode(invalid_id),
        None,
    ]

    classified = classify_readings(parse_readings(kafka_frame(spark, payloads)))

    rows = shape_quarantine(classified).collect()
    by_offset = {row.offset: row for row in rows}

    assert shape_readings(classified).count() == 0
    assert len(rows) == len(payloads)

    assert by_offset[0].error_reason == "malformed_json_or_invalid_type"
    assert by_offset[1].error_reason == "missing_or_invalid_recorded_at"
    assert by_offset[2].error_reason == "missing_or_invalid_value"
    assert by_offset[3].error_reason == "missing_serial_number"
    assert by_offset[4].error_reason == "malformed_json_or_invalid_type"
    assert by_offset[5].error_reason == "invalid_serial_number_type"
    assert by_offset[6].error_reason == "invalid_event_id"

    for offset, payload in enumerate(payloads):
        row = by_offset[offset]

        assert row.topic == "sensor-readings"
        assert row.partition == 2
        assert row.kafka_date == date(2026, 12, 29)
        assert row.error_reason is not None

        if payload is None:
            assert row.payload is None
        else:
            assert bytes(row.payload) == payload


def test_late_reading_uses_event_date(
    spark: SparkSession,
) -> None:
    payload = encode(reading_payload())

    classified = classify_readings(parse_readings(kafka_frame(spark, [payload])))

    row = shape_readings(classified).first()

    assert row.recorded_date == date(2026, 12, 28)


def test_invalid_recorded_at_is_quarantined(
    spark: SparkSession,
) -> None:
    payload = encode(reading_payload(recorded_at=9_223_372_036_854_775_807))

    classified = classify_readings(parse_readings(kafka_frame(spark, [payload])))

    assert shape_readings(classified).count() == 0

    row = shape_quarantine(classified).first()

    assert row.error_reason == "invalid_recorded_at"


def test_event_identifier_is_deterministic() -> None:
    reading = reading_payload()

    assert is_valid_event_id(
        reading["event_id"],
        reading["serial_number"],
        reading["recorded_at"],
    )

    assert not is_valid_event_id(
        reading["event_id"],
        reading["serial_number"],
        reading["recorded_at"] + 1,
    )

    assert not is_valid_event_id(None, "SENSOR-001", RECORDED_AT)
