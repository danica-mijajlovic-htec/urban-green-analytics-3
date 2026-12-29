import logging
from datetime import date

from pyspark.sql import DataFrame, SparkSession

from etl.ingestion.config import (
    CHECKPOINT_PATH,
    QUARANTINE_PATH,
    RAW_PATH,
    STAGING_PATH,
    StreamingConfig,
)
from etl.ingestion.merging import merge_quarantine, merge_readings
from etl.ingestion.parsing import (
    classify_readings,
    parse_readings,
    shape_quarantine,
    shape_readings,
)
from etl.ingestion.publication import (
    LakeObjects,
    publish_partitions,
    read_existing_partitions,
)

log = logging.getLogger(__name__)


def read_kafka_stream(
    spark: SparkSession,
    config: StreamingConfig,
) -> DataFrame:
    """Read sensor messages incrementally from Kafka."""
    return (
        spark.readStream.format("kafka")
        .option(
            "kafka.bootstrap.servers",
            config.kafka_bootstrap_servers,
        )
        .option("subscribe", config.kafka_topic)
        .option("startingOffsets", "earliest")
        .option(
            "maxOffsetsPerTrigger",
            config.max_offsets_per_trigger,
        )
        .option("failOnDataLoss", "true")
        .load()
    )


def affected_dates(
    data: DataFrame,
    partition_column: str,
) -> list[date]:
    """Collect the distinct dates affected by incoming messages."""
    return [
        row[partition_column]
        for row in data.select(partition_column).distinct().collect()
    ]


def process_batch(
    messages: DataFrame,
    batch_id: int,
    objects: LakeObjects,
) -> None:
    """Process and publish one streaming micro-batch."""
    spark = messages.sparkSession

    classified = classify_readings(parse_readings(messages)).drop("_json").persist()

    try:
        message_count = classified.count()

        if message_count == 0:
            return

        log.info(
            "Processing batch %s with %s messages",
            batch_id,
            message_count,
        )

        incoming = shape_readings(classified)
        invalid = shape_quarantine(classified)

        recorded_dates = affected_dates(
            incoming,
            "recorded_date",
        )

        existing = read_existing_partitions(
            spark,
            objects,
            incoming,
            RAW_PATH,
            "recorded_date",
            recorded_dates,
            "readings.parquet",
        )

        merged, conflicts = merge_readings(
            existing,
            incoming,
        )

        quarantined = invalid.unionByName(conflicts).persist()

        try:
            kafka_dates = affected_dates(
                quarantined,
                "kafka_date",
            )

            existing_quarantine = read_existing_partitions(
                spark,
                objects,
                quarantined,
                QUARANTINE_PATH,
                "kafka_date",
                kafka_dates,
                "messages.parquet",
            )

            merged_quarantine = merge_quarantine(
                existing_quarantine,
                quarantined,
            )

            publish_partitions(
                objects,
                merged_quarantine,
                QUARANTINE_PATH,
                "kafka_date",
                "messages.parquet",
                batch_id,
            )

            publish_partitions(
                objects,
                merged,
                RAW_PATH,
                "recorded_date",
                "readings.parquet",
                batch_id,
            )

            log.info(
                "Batch %s published successfully",
                batch_id,
            )

        finally:
            quarantined.unpersist()

    finally:
        classified.unpersist()


def main() -> None:
    logging.basicConfig(level=logging.INFO)

    config = StreamingConfig()

    spark = (
        SparkSession.builder.appName("sensor-readings-ingestion")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )

    try:
        objects = LakeObjects(spark)

        try:
            log.info("Cleaning up leftover staging objects")
            objects.delete_prefix(f"{STAGING_PATH}/")

            stream = read_kafka_stream(spark, config)

            writer = (
                stream.writeStream.queryName("sensor-readings-ingestion")
                .outputMode("append")
                .option("checkpointLocation", CHECKPOINT_PATH)
                .foreachBatch(
                    lambda batch, batch_id: process_batch(
                        batch,
                        batch_id,
                        objects,
                    )
                )
            )

            log.info("Starting Kafka backlog processing")

            backfill = writer.trigger(availableNow=True).start()

            try:
                backfill.awaitTermination()
            finally:
                if backfill.isActive:
                    backfill.stop()

            log.info("Backlog processing completed")

            log.info(
                "Starting regular streaming with trigger interval %s",
                config.trigger_interval,
            )

            query = writer.trigger(
                processingTime=config.trigger_interval,
            ).start()

            try:
                query.awaitTermination()
            finally:
                if query.isActive:
                    query.stop()

        finally:
            objects.close()

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
