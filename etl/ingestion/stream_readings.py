"""Streams sensor readings from Kafka into the data lake.

Runs as the spark-readings-ingestion service. See README.md.
"""

import logging
from datetime import date

import boto3
from botocore.config import Config
from lake import CONTROL, QUARANTINE, READINGS, Dataset, Lake
from pyspark.sql import DataFrame, SparkSession
from readings import (
    merge_readings,
    merge_rejected,
    parse_messages,
    rejected_messages,
    valid_readings,
)

KAFKA = "kafka:9092"
TOPIC = "sensor-readings"
# A folder inside the prefix, because the key of the job has no
# rights on the prefix itself.
CHECKPOINT = f"s3a://{CONTROL}/checkpoints/sensor_readings/stream"

# Every batch rewrites the file of the current day. This keeps the lake
# at most a few minutes behind without rewriting it all the time.
TRIGGER = "5 minutes"
MAX_MESSAGES_PER_BATCH = 100_000

SETTINGS = {
    # Days are UTC days, whatever the time zone of the machine is.
    "spark.sql.session.timeZone": "UTC",
    # The job has one core, so the default of 200 only adds work.
    "spark.sql.shuffle.partitions": "4",
    "spark.sql.parquet.outputTimestampType": "TIMESTAMP_MICROS",
    # Writes checkpoint files in place. The default renames them, and
    # an object store can't rename.
    "spark.sql.streaming.checkpointFileManagerClass": (
        "org.apache.spark.internal.io.cloud.AbortableStreamBasedCheckpointFileManager"
    ),
}

log = logging.getLogger("ingestion")


def publish_batch(lake: Lake, messages: DataFrame, batch_id: int) -> None:
    """Writes one batch to the lake.

    Spark repeats a batch that was interrupted. That is safe, because
    readings that are already in the lake are recognized and kept once.
    """
    parsed = parse_messages(messages).persist()
    incoming = valid_readings(parsed)
    days = days_of(incoming, READINGS)
    merged = merge_readings(lake.read_days(READINGS, days), incoming).persist()
    rejected = rejected_messages(parsed).unionByName(rejected_messages(merged))
    rejected_days = days_of(rejected, QUARANTINE)

    if rejected_days:
        stored = lake.read_days(QUARANTINE, rejected_days)
        lake.replace_days(QUARANTINE, merge_rejected(stored, rejected), batch_id)
    if days:
        accepted = merged.where("error IS NULL").drop("error")
        lake.replace_days(READINGS, accepted, batch_id)

    log.info(
        "batch %d: %d messages, %d days of readings, %d messages to quarantine",
        batch_id,
        parsed.count(),
        len(days),
        rejected.count() if rejected_days else 0,
    )
    merged.unpersist()
    parsed.unpersist()


def days_of(rows: DataFrame, dataset: Dataset) -> list[date]:
    return [row[0] for row in rows.select(dataset.day_column).distinct().collect()]


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s")
    log.setLevel(logging.INFO)

    builder = SparkSession.builder.appName("sensor-readings-ingestion")
    spark = builder.config(map=SETTINGS).getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    # The key comes from the environment, the same one that Spark uses.
    s3 = boto3.client(
        "s3",
        endpoint_url=spark.conf.get("spark.hadoop.fs.s3a.endpoint"),
        region_name=spark.conf.get("spark.hadoop.fs.s3a.endpoint.region"),
        config=Config(s3={"addressing_style": "path"}),
    )
    lake = Lake(spark, s3)
    lake.clear_staging()

    messages = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA)
        .option("subscribe", TOPIC)
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", MAX_MESSAGES_PER_BATCH)
        .load()
    )
    stream = messages.writeStream.option("checkpointLocation", CHECKPOINT).foreachBatch(
        lambda batch, batch_id: publish_batch(lake, batch, batch_id)
    )

    # First everything that is waiting, one batch right after another,
    # and only then a batch every 5 minutes.
    log.info("catching up")
    stream.trigger(availableNow=True).start().awaitTermination()
    log.info("caught up, a new batch starts every %s", TRIGGER)
    stream.trigger(processingTime=TRIGGER).start().awaitTermination()


if __name__ == "__main__":
    main()
