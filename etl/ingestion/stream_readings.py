"""Stream sensor readings from Kafka into the data lake."""

from merge import merge_quarantine, merge_readings
from publish import CONTROL, clear_staging, publish, read_existing
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf
from transforms import parse, quarantined_messages, valid_readings

READINGS = "raw/kafka/sensor_readings"
QUARANTINE = "quarantine/kafka/sensor_readings"
CHECKPOINT = f"s3a://{CONTROL}/checkpoints/sensor_readings/stream"


def distinct_values(df: DataFrame, column: str) -> list:
    return sorted(row[0] for row in df.select(column).distinct().collect())


def quarantine(spark: SparkSession, messages: DataFrame) -> None:
    dated = messages.withColumn("kafka_date", sf.to_date("kafka_timestamp"))
    days = distinct_values(dated, "kafka_date")
    if not days:
        return
    incoming = dated.drop("kafka_date")
    existing = read_existing(spark, QUARANTINE, "kafka_date", days, "messages.parquet")
    if existing is None:
        existing = incoming.limit(0)
    merged = merge_quarantine(existing, incoming).withColumn(
        "kafka_date", sf.to_date("kafka_timestamp")
    )
    publish(merged, QUARANTINE, "kafka_date", "messages.parquet")


def process_batch(batch: DataFrame, batch_id: int) -> None:
    spark = batch.sparkSession
    parsed = parse(batch).persist()
    valid = valid_readings(parsed).persist()
    try:
        invalid = quarantined_messages(parsed).drop("kafka_date")
        days = distinct_values(valid, "recorded_date")
        print(f"batch {batch_id}: {len(days)} dates", flush=True)
        if not days:
            quarantine(spark, invalid)
            return

        incoming = valid.drop("recorded_date")
        existing = read_existing(
            spark, READINGS, "recorded_date", days, "readings.parquet"
        )
        if existing is None:
            existing = incoming.limit(0)
        accepted, conflicts = merge_readings(existing, incoming)

        # Quarantine first: conflicts are computed from the old objects.
        quarantine(spark, invalid.unionByName(conflicts))
        publish(
            accepted.withColumn(
                "recorded_date",
                sf.to_date(sf.timestamp_seconds("recorded_at")),
            ),
            READINGS,
            "recorded_date",
            "readings.parquet",
        )
        print(f"batch {batch_id}: done", flush=True)
    finally:
        valid.unpersist()
        parsed.unpersist()


def main() -> None:
    spark = (
        SparkSession.builder.appName("sensor-readings-stream")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.cores.max", "1")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    # Remove leftover temporary files from previous failed runs.
    clear_staging()

    messages = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", "kafka:9092")
        .option("subscribe", "sensor-readings")
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", 200_000)
        .load()
    )

    # Catch up on available Kafka messages without waiting.
    (
        messages.writeStream.foreachBatch(process_batch)
        .option("checkpointLocation", CHECKPOINT)
        .trigger(availableNow=True)
        .start()
        .awaitTermination()
    )

    # Continue processing new messages every five minutes.
    (
        messages.writeStream.foreachBatch(process_batch)
        .option("checkpointLocation", CHECKPOINT)
        .trigger(processingTime="5 minutes")
        .start()
        .awaitTermination()
    )


if __name__ == "__main__":
    main()
