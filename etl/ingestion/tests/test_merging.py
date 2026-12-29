from datetime import date, datetime, timezone

from pyspark.sql import DataFrame, SparkSession

from etl.ingestion.merging import merge_quarantine, merge_readings

RAW_SCHEMA = (
    "event_id STRING, serial_number STRING, recorded_at LONG, "
    "value DOUBLE, payload BINARY, kafka_timestamp TIMESTAMP, "
    "topic STRING, partition INT, offset LONG, recorded_date DATE"
)

QUARANTINE_SCHEMA = (
    "payload BINARY, kafka_timestamp TIMESTAMP, topic STRING, "
    "partition INT, offset LONG, error_reason STRING, kafka_date DATE"
)

TIMESTAMP = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
PARTITION_DATE = date(2026, 12, 28)


def reading(
    event_id: str,
    value: float,
    offset: int,
) -> tuple:
    return (
        event_id,
        f"SENSOR-{event_id}",
        int(TIMESTAMP.timestamp()),
        value,
        f"{event_id}:{value}".encode(),
        TIMESTAMP,
        "sensor-readings",
        0,
        offset,
        PARTITION_DATE,
    )


def raw_frame(
    spark: SparkSession,
    rows: list[tuple],
) -> DataFrame:
    return spark.createDataFrame(rows, schema=RAW_SCHEMA)


def quarantine_message(
    payload: bytes,
    offset: int,
    reason: str = "conflicting_event_id",
    timestamp: datetime = TIMESTAMP,
) -> tuple:
    return (
        payload,
        timestamp,
        "sensor-readings",
        0,
        offset,
        reason,
        PARTITION_DATE,
    )


def test_merge_preserves_existing_and_adds_new(
    spark: SparkSession,
) -> None:
    existing = raw_frame(
        spark,
        [
            reading("A", 24.5, 1),
            reading("B", 18.0, 2),
        ],
    )

    incoming = raw_frame(
        spark,
        [
            reading("C", 21.5, 3),
        ],
    )

    merged, conflicts = merge_readings(existing, incoming)

    assert {row.event_id for row in merged.collect()} == {
        "A",
        "B",
        "C",
    }
    assert conflicts.count() == 0


def test_existing_duplicate_preserves_original_metadata(
    spark: SparkSession,
) -> None:
    existing = raw_frame(
        spark,
        [reading("A", 24.5, 1)],
    )

    incoming = raw_frame(
        spark,
        [reading("A", 24.5, 100)],
    )

    merged, conflicts = merge_readings(existing, incoming)

    rows = merged.collect()

    assert len(rows) == 1
    assert rows[0].value == 24.5
    assert rows[0].offset == 1
    assert conflicts.count() == 0


def test_conflict_preserves_accepted_reading(
    spark: SparkSession,
) -> None:
    existing = raw_frame(
        spark,
        [reading("A", 24.5, 1)],
    )

    incoming = raw_frame(
        spark,
        [reading("A", 30.0, 2)],
    )

    merged, conflicts = merge_readings(existing, incoming)

    accepted_rows = merged.collect()
    rejected_rows = conflicts.collect()

    assert len(accepted_rows) == 1
    assert accepted_rows[0].value == 24.5
    assert accepted_rows[0].offset == 1

    assert len(rejected_rows) == 1
    assert rejected_rows[0].offset == 2
    assert rejected_rows[0].error_reason == "conflicting_event_id"
    assert bytes(rejected_rows[0].payload) == b"A:30.0"


def test_duplicate_readings_in_same_batch(
    spark: SparkSession,
) -> None:
    existing = raw_frame(spark, [])

    incoming = raw_frame(
        spark,
        [
            reading("A", 24.5, 10),
            reading("A", 24.5, 5),
            reading("A", 24.5, 20),
        ],
    )

    merged, conflicts = merge_readings(existing, incoming)

    rows = merged.collect()

    assert len(rows) == 1
    assert rows[0].value == 24.5
    assert rows[0].offset == 5
    assert conflicts.count() == 0


def test_conflicting_new_readings_are_all_quarantined(
    spark: SparkSession,
) -> None:
    existing = raw_frame(spark, [])

    incoming = raw_frame(
        spark,
        [
            reading("A", 24.5, 1),
            reading("A", 30.0, 2),
            reading("A", 35.0, 3),
            reading("B", 18.0, 4),
        ],
    )

    merged, conflicts = merge_readings(existing, incoming)

    accepted_rows = merged.collect()
    rejected_rows = conflicts.collect()

    assert len(accepted_rows) == 1
    assert accepted_rows[0].event_id == "B"

    assert len(rejected_rows) == 3
    assert {row.offset for row in rejected_rows} == {1, 2, 3}
    assert all(row.error_reason == "conflicting_event_id" for row in rejected_rows)


def test_merge_is_idempotent(
    spark: SparkSession,
) -> None:
    existing = raw_frame(
        spark,
        [reading("A", 24.5, 1)],
    )

    incoming = raw_frame(
        spark,
        [
            reading("B", 18.0, 2),
            reading("C", 30.0, 3),
        ],
    )

    first_merge, _ = merge_readings(existing, incoming)

    published = spark.createDataFrame(
        first_merge.collect(),
        schema=RAW_SCHEMA,
    )

    second_merge, conflicts = merge_readings(
        published,
        incoming,
    )

    first_rows = published.orderBy("event_id").collect()
    second_rows = second_merge.orderBy("event_id").collect()

    assert first_rows == second_rows
    assert conflicts.count() == 0


def test_empty_batch_preserves_existing_readings(
    spark: SparkSession,
) -> None:
    existing = raw_frame(
        spark,
        [reading("A", 24.5, 1)],
    )

    incoming = raw_frame(spark, [])

    merged, conflicts = merge_readings(existing, incoming)

    assert merged.collect() == existing.collect()
    assert conflicts.count() == 0


def test_quarantine_merge_deduplicates_retries(
    spark: SparkSession,
) -> None:
    existing = spark.createDataFrame(
        [quarantine_message(b"invalid", 1)],
        schema=QUARANTINE_SCHEMA,
    )

    incoming = spark.createDataFrame(
        [
            quarantine_message(b"invalid", 1),
            quarantine_message(b"another-invalid", 2),
        ],
        schema=QUARANTINE_SCHEMA,
    )

    result = merge_quarantine(existing, incoming).collect()

    assert len(result) == 2
    assert {row.offset for row in result} == {1, 2}


def test_quarantine_preserves_distinct_messages(
    spark: SparkSession,
) -> None:
    existing = spark.createDataFrame(
        [quarantine_message(b"first", 1)],
        schema=QUARANTINE_SCHEMA,
    )

    incoming = spark.createDataFrame(
        [
            quarantine_message(b"second", 1),
            quarantine_message(
                b"first",
                1,
                timestamp=TIMESTAMP.replace(hour=13),
            ),
        ],
        schema=QUARANTINE_SCHEMA,
    )

    result = merge_quarantine(existing, incoming).collect()

    assert len(result) == 3
