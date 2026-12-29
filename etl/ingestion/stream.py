"""Stream sensor readings from Kafka into the lake."""

import boto3
from botocore.config import Config
from parsing import from_kafka, parse_messages
from publish import clear_staging, process_batch
from pyspark.sql import DataFrame, SparkSession

BOOTSTRAP_SERVERS = "kafka:9092"
CHECKPOINT = "s3a://urban-green-control/checkpoints/sensor_readings/stream"
MAX_MESSAGES_PER_BATCH = 100_000
TRIGGER_INTERVAL = "5 minutes"


def main() -> None:
    spark = (
        SparkSession.builder.appName("sensor-stream")
        .config("spark.cores.max", "1")
        # The default of 200 only adds overhead to batches this small.
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )
    s3 = s3_client(spark)
    clear_staging(s3)

    def write_batch(batch: DataFrame, batch_id: int) -> None:
        # Cached, so Kafka is not read again for every write.
        parsed = parse_messages(from_kafka(batch)).persist()
        try:
            process_batch(parsed, s3)
        finally:
            parsed.unpersist()

    records = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
        .option("subscribe", "sensor-readings")
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", MAX_MESSAGES_PER_BATCH)
        .load()
    )
    writer = records.writeStream.foreachBatch(write_batch).option(
        "checkpointLocation", CHECKPOINT
    )
    # Catch up on the backlog without waiting, then run at intervals.
    writer.trigger(availableNow=True).start().awaitTermination()
    writer.trigger(processingTime=TRIGGER_INTERVAL).start().awaitTermination()


def s3_client(spark: SparkSession):
    # Same address as S3A; the keys come from the AWS_* variables.
    conf = spark.sparkContext.getConf()
    return boto3.client(
        "s3",
        endpoint_url=conf.get("spark.hadoop.fs.s3a.endpoint"),
        region_name=conf.get("spark.hadoop.fs.s3a.endpoint.region"),
        config=Config(s3={"addressing_style": "path"}),
    )


if __name__ == "__main__":
    main()
