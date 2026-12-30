"""Check that every message on the topic is in the lake exactly once."""

from parsing import from_kafka
from publish import MESSAGE_KEY, QUARANTINE, READINGS
from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as sf
from stream import BOOTSTRAP_SERVERS, CHECKPOINT, s3_client

POSITION = ["partition", "offset"]


def main() -> None:
    spark = SparkSession.builder.appName("check-lake").getOrCreate()
    s3 = s3_client(spark)

    processed = read_topic(spark, endingOffsets=processed_offsets(s3))
    recorded_day = sf.to_date(sf.timestamp_seconds("recorded_at"))
    stored = read_lake(spark, s3, READINGS, recorded_day)
    # The quarantine has no files until a malformed message arrives.
    if lake_files(s3, QUARANTINE):
        quarantine = read_lake(spark, s3, QUARANTINE, sf.to_date("kafka_timestamp"))
        stored = stored.union(quarantine)
    report(processed, stored)
    waiting = read_topic(spark).count() - processed.count()
    print(f"waiting for the next batch: {waiting}")


def read_topic(spark, **options) -> DataFrame:
    records = (
        spark.read.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
        .option("subscribe", "sensor-readings")
        .options(**options)
        .load()
    )
    return from_kafka(records)


def processed_offsets(s3) -> str:
    """Where the last finished batch ends, as Kafka's endingOffsets."""
    bucket, prefix = CHECKPOINT.removeprefix("s3a://").split("/", 1)
    commits = s3.list_objects_v2(Bucket=bucket, Prefix=f"{prefix}/commits/")
    names = [item["Key"].rsplit("/", 1)[1] for item in commits["Contents"]]
    # MinIO also lists the folder itself, which has no batch number.
    last = max(int(name) for name in names if name.isdigit())
    batch = s3.get_object(Bucket=bucket, Key=f"{prefix}/offsets/{last}")
    return batch["Body"].read().decode().splitlines()[-1]


def report(sent: DataFrame, stored: DataFrame) -> None:
    missing = sent.join(stored, POSITION, "left_anti").count()
    # Not found as sent, though its position is there.
    changed = sent.join(stored, MESSAGE_KEY, "left_anti").count() - missing
    repeated = stored.groupBy(POSITION).count().where("count > 1").count()
    print(f"checked on the topic: {sent.count()}")
    print(f"missing from the lake: {missing}")
    print(f"in the lake more than once: {repeated}")
    print(f"changed in the lake: {changed}")
    print(f"filed under the wrong day: {stored.where('wrong_day').count()}")


def read_lake(spark, s3, target, day: Column) -> DataFrame:
    folder = sf.regexp_extract(
        sf.input_file_name(), f"{target.partition}=([0-9-]+)/", 1
    )
    wrong_day = (folder.cast("date") != day).alias("wrong_day")
    files = spark.read.parquet(*lake_files(s3, target))
    return files.select(*MESSAGE_KEY, wrong_day)


def lake_files(s3, target) -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket=target.bucket, Prefix=f"{target.prefix}/"
    )
    return [
        f"s3a://{target.bucket}/{item['Key']}"
        for page in pages
        for item in page.get("Contents", [])
    ]


if __name__ == "__main__":
    main()
