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
    merge_messages,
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
    messages that are already in the lake are recognized.
    """
    parsed = parse_messages(messages).persist()
    counts = {}
    for dataset, rows in (
        (QUARANTINE, rejected_messages(parsed)),
        (READINGS, valid_readings(parsed)),
    ):
        counts[dataset] = rows.count()
        days = days_of(rows, dataset)
        if days:
            merged = merge_messages(lake.read_days(dataset, days), rows)
            lake.replace_days(dataset, merged, batch_id)
    log.info(
        "batch %d: %d readings, %d messages to quarantine",
        batch_id,
        counts[READINGS],
        counts[QUARANTINE],
    )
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
