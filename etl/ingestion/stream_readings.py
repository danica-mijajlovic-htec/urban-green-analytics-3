"""Moves sensor readings from Kafka to the lake. See README.md."""

import time

from lake import DailyFiles
from pyspark.sql import DataFrame, SparkSession
from readings import (
    kafka_date,
    merge_readings,
    merge_rejected,
    parse_messages,
    recorded_date,
    rejected_messages,
    valid_readings,
)

LAKE = "s3a://urban-green-lake"
CONTROL = "s3a://urban-green-control"


def store_batch(messages: DataFrame, lake: str = LAKE, control: str = CONTROL) -> str:
    """Merge a batch into the lake. Storing it twice changes nothing."""
    readings = DailyFiles(
        root=f"{lake}/raw/kafka/sensor_readings",
        day_name="recorded_date",
        day=recorded_date(),
        file_name="readings.parquet",
        staging=f"{control}/staging/sensor_readings/readings",
    )
    quarantine = DailyFiles(
        root=f"{lake}/quarantine/kafka/sensor_readings",
        day_name="kafka_date",
        day=kafka_date(),
        file_name="messages.parquet",
        staging=f"{control}/staging/sensor_readings/quarantine",
    )
    parsed = parse_messages(messages).cache()
    good = valid_readings(parsed)
    days = readings.days(good)
    merged, conflicts = merge_readings(readings.read(days, good), good)

    # Quarantine goes first, because conflicts are found by comparing
    # with the readings that were in the lake before this batch.

    bad = rejected_messages(parsed).unionByName(conflicts).cache()
    bad_days = quarantine.days(bad)

    if bad_days:
        quarantine.replace(merge_rejected(quarantine.read(bad_days, bad), bad))
    if days:
        readings.replace(merged)

    summary = (
        f"{parsed.count()} messages, {bad.count()} to quarantine, "
        f"{len(days)} days written"
    )

    bad.unpersist()
    parsed.unpersist()
    return summary


def handle_batch(messages: DataFrame, batch_id: int) -> None:
    start = time.monotonic()
    summary = store_batch(messages)
    print(f"Batch {batch_id}: {summary} in {time.monotonic() - start:.0f} s")


def main() -> None:
    spark = (
        SparkSession.builder.appName("sensor-readings")
        # Days are UTC days, whatever the time zone of the machine.
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        # The default of 200 is for far more data than we have.
        .config("spark.sql.shuffle.partitions", 4)
        # Our key can't look at the folders above its own.
        .config("spark.hadoop.fs.s3a.performance.flags", "mkdir")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    messages = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", "kafka-broker:9092")
        .option("subscribe", "sensor-readings")
        # Only for the first start. After that the checkpoint decides.
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", 200_000)
        .load()
    )

    # First catch up without waiting, then look for new messages every
    # 5 minutes. Both use the same checkpoint.
    for trigger in ({"availableNow": True}, {"processingTime": "5 minutes"}):
        query = (
            messages.writeStream.foreachBatch(handle_batch)
            .option(
                "checkpointLocation", f"{CONTROL}/checkpoints/sensor_readings/stream"
            )
            .trigger(**trigger)
            .start()
        )
        query.awaitTermination()


if __name__ == "__main__":
    main()
