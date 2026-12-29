import json
from datetime import datetime, timezone

import pytest
from pyspark.sql import functions as sf
from stream_readings import store_batch

ARRIVED = datetime(2026, 10, 2, 8, 0, tzinfo=timezone.utc)
KAFKA_COLUMNS = (
    "value binary, topic string, partition int, offset long, timestamp timestamp"
)
FIRST_DAY = 1577923200  # 2020-01-02 00:00 UTC
NEXT_DAY = FIRST_DAY + 86400


def reading(number, recorded_at=FIRST_DAY, value=1.0):
    return json.dumps(
        {
            "event_id": f"00000000-0000-0000-0000-{number:012}",
            "serial_number": "UG-001-2-D8B993",
            "recorded_at": recorded_at,
            "value": value,
        }
    )


@pytest.fixture
def lake(spark, tmp_path):
    return Lake(spark, tmp_path)


class Lake:
    """A lake in a temporary folder."""

    def __init__(self, spark, folder):
        self.spark = spark
        self.folder = folder
        self.offset = 0

    def send(self, *texts):
        """Make a batch of messages, with the offsets that come next."""
        rows = []
        for text in texts:
            rows.append((text.encode(), "sensor-readings", 0, self.offset, ARRIVED))
            self.offset += 1
        return self.spark.createDataFrame(rows, KAFKA_COLUMNS)

    def store(self, batch):
        store_batch(
            batch, f"file://{self.folder}/lake", f"file://{self.folder}/control"
        )

    def readings(self):
        root = self.folder / "lake/raw/kafka/sensor_readings"
        rows = self.spark.read.parquet(str(root)).orderBy("event_id").collect()
        return [
            (int(r["event_id"][-12:]), str(r["recorded_date"]), r["value"])
            for r in rows
        ]

    def quarantine(self):
        root = self.folder / "lake/quarantine/kafka/sensor_readings"
        if not root.exists():
            return []
        rows = self.spark.read.parquet(str(root)).orderBy("offset").collect()
        return [(r["offset"], str(r["kafka_date"]), r["error"]) for r in rows]

    def files(self):
        return sorted(
            str(f.relative_to(self.folder / "lake"))
            for f in self.folder.glob("lake/**/*.parquet")
        )


def test_each_day_has_one_file(lake):
    lake.store(lake.send(reading(1), reading(2, NEXT_DAY), "not json"))
    lake.store(lake.send(reading(3)))

    root = "raw/kafka/sensor_readings"
    assert lake.files() == [
        "quarantine/kafka/sensor_readings/kafka_date=2026-10-02/messages.parquet",
        f"{root}/recorded_date=2020-01-02/readings.parquet",
        f"{root}/recorded_date=2020-01-03/readings.parquet",
    ]


def test_stored_reading_has_the_columns_of_the_lake_design(lake):
    text = reading(1)
    lake.store(lake.send(text))

    root = lake.folder / "lake/raw/kafka/sensor_readings"
    stored = lake.spark.read.parquet(str(root))
    assert dict(stored.dtypes) == {
        "event_id": "string",
        "serial_number": "string",
        "recorded_at": "bigint",
        "value": "double",
        "payload": "binary",
        "kafka_timestamp": "timestamp",
        "topic": "string",
        "partition": "int",
        "offset": "bigint",
        "recorded_date": "date",
    }
    row = stored.withColumn("sent", sf.unix_timestamp("kafka_timestamp")).first()
    assert row["sent"] == ARRIVED.timestamp()
    assert (row["topic"], row["partition"], row["offset"]) == ("sensor-readings", 0, 0)
    assert bytes(row["payload"]) == text.encode()


def test_late_reading_joins_its_own_day(lake):
    lake.store(lake.send(reading(1), reading(2, NEXT_DAY)))
    lake.store(lake.send(reading(3)))

    assert lake.readings() == [
        (1, "2020-01-02", 1.0),
        (2, "2020-01-03", 1.0),
        (3, "2020-01-02", 1.0),
    ]


def test_repeated_batch_changes_nothing(lake):
    batch = lake.send(reading(1), reading(2), "not json")
    lake.store(batch)
    lake.store(batch)

    assert [r[0] for r in lake.readings()] == [1, 2]
    assert lake.quarantine() == [(2, "2026-10-02", "invalid JSON or type")]


def test_reading_sent_again_is_stored_once(lake):
    lake.store(lake.send(reading(1), reading(1)))
    lake.store(lake.send(reading(1)))

    assert lake.readings() == [(1, "2020-01-02", 1.0)]
    assert lake.quarantine() == []


def test_stored_reading_wins_over_a_different_one(lake):
    lake.store(lake.send(reading(1, value=1.0)))
    lake.store(lake.send(reading(1, value=2.0)))

    assert lake.readings() == [(1, "2020-01-02", 1.0)]
    assert lake.quarantine() == [(1, "2026-10-02", "conflicting event_id")]


def test_conflict_within_a_batch_goes_to_quarantine(lake):
    lake.store(lake.send(reading(1, value=1.0), reading(1, value=2.0), reading(2)))

    assert [r[0] for r in lake.readings()] == [2]
    assert [r[0] for r in lake.quarantine()] == [0, 1]


def test_batch_with_only_bad_messages(lake):
    lake.store(lake.send("not json"))
    assert len(lake.quarantine()) == 1
