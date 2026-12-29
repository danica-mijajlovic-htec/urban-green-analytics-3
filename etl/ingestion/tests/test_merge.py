from datetime import datetime

from merge import merge_readings

SCHEMA = (
    "event_id string, serial_number string, recorded_at long, value double, "
    "payload binary, kafka_timestamp timestamp, topic string, "
    "partition int, offset long"
)


def row(event_id, value, offset):
    source = (bytearray(b"x"), datetime(2026, 1, 1), "t", 0, offset)
    return (event_id, "SN-1", 100, value, *source)


def test_deduplicates_and_finds_conflicts(spark):
    existing = spark.createDataFrame([row("a", 1.0, 0)], SCHEMA)
    incoming = spark.createDataFrame(
        [
            row("a", 1.0, 1),
            row("a", 2.0, 2),
            row("b", 1.0, 3),
            row("b", 1.0, 4),
            row("c", 1.0, 5),
            row("c", 2.0, 6),
        ],
        SCHEMA,
    )

    accepted, conflicts = merge_readings(existing, incoming)

    assert sorted((r.event_id, r.offset) for r in accepted.collect()) == [
        ("a", 0),
        ("b", 3),
    ]
    assert sorted(r.offset for r in conflicts.collect()) == [2, 5, 6]
