"""Compare the topic with the lake, message by message.

Every message the stream says it has processed has to be in the lake
exactly once, in raw or in quarantine. Exits with 1 if one is not.
"""

import json
import sys

from publish import QUARANTINE, READINGS, Target
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as sf
from stream import BOOTSTRAP_SERVERS, CHECKPOINT, s3_client

TOPIC = "sensor-readings"
PLACE = ["partition", "offset"]


def main() -> None:
    spark = SparkSession.builder.appName("check-lake").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    s3 = s3_client(spark)

    # First how far the stream is, then the lake. The other way round,
    # a batch that ends in between would look like missing messages.
    batch, ends = processed_offsets(s3)
    topic = read_topic(spark, ends)
    readings = up_to(read_lake(spark, s3, READINGS), ends).persist()
    rejected = up_to(read_lake(spark, s3, QUARANTINE), ends)

    print(f"Processed up to batch {batch}: {ends}")
    counts = {
        "readings in raw": readings.count(),
        "messages in quarantine": rejected.count(),
    }
    problems = compare(
        with_fingerprint(topic),
        with_fingerprint(readings).unionByName(with_fingerprint(rejected)),
    )
    problems["in the wrong day"] = wrong_day(readings).count()
    for name, count in {**counts, **sent_twice(readings), **late(readings)}.items():
        print(f"{name:>30}: {count}")
    print("Problems, all of them should be 0")
    for name, count in problems.items():
        print(f"{name:>30}: {count}")
    if any(problems.values()):
        sys.exit("FAILED")
    print("OK: every processed message is in the lake exactly once")


def compare(topic: DataFrame, lake: DataFrame) -> dict[str, int]:
    """Count the messages that are not in the lake exactly once."""
    stored = lake.groupBy(PLACE).agg(
        sf.count("*").alias("copies"), sf.max("fingerprint").alias("stored")
    )
    row = (
        topic.join(stored, PLACE, "full")
        .agg(
            sf.count_if(sf.col("copies").isNull()).alias("missing from the lake"),
            sf.count_if(sf.col("copies") > 1).alias("in the lake twice"),
            sf.count_if(sf.col("fingerprint") != sf.col("stored")).alias("changed"),
            sf.count_if(sf.col("fingerprint").isNull()).alias("not on the topic"),
        )
        .first()
    )
    return row.asDict()


def with_fingerprint(messages: DataFrame) -> DataFrame:
    """A message's place, and a short stand-in for what it says."""
    return messages.select(
        *PLACE, sf.xxhash64("payload", "kafka_timestamp").alias("fingerprint")
    )


def wrong_day(readings: DataFrame) -> DataFrame:
    day = sf.to_date(sf.timestamp_seconds("recorded_at"))
    return readings.where(sf.col("folder_date") != day.cast("string"))


def sent_twice(readings: DataFrame) -> dict[str, int]:
    """Readings that reached the topic more than once. Not a problem."""
    copies = readings.groupBy("event_id").count()
    extra = copies.agg(sf.sum(sf.col("count") - 1)).first()[0]
    return {"readings sent again": extra or 0}


def late(readings: DataFrame) -> dict[str, int]:
    """Readings behind a newer one from the same sensor."""
    sent = Window.partitionBy("serial_number", "partition").orderBy("offset")
    before = sent.rowsBetween(Window.unboundedPreceding, -1)
    # A reading sent again isn't late, only its first copy counts.
    first = sf.row_number().over(
        Window.partitionBy("event_id").orderBy("kafka_timestamp")
    )
    delay = sf.unix_timestamp("kafka_timestamp") - sf.col("recorded_at")
    row = (
        readings.withColumn("newest", sf.max("recorded_at").over(before))
        .withColumn("copy", first)
        .where("recorded_at < newest AND copy = 1")
        .agg(sf.count("*"), sf.max(delay))
        .first()
    )
    return {"late readings": row[0], "longest delay in minutes": (row[1] or 0) // 60}


def processed_offsets(s3) -> tuple[int, dict[str, int]]:
    """The last batch the stream finished, and where it ended."""
    bucket, folder = CHECKPOINT.removeprefix("s3a://").split("/", 1)
    commits = [
        key.rsplit("/", 1)[1] for key in list_keys(s3, bucket, f"{folder}/commits/")
    ]
    batch = max(int(name) for name in commits if name.isdigit())
    plan = s3.get_object(Bucket=bucket, Key=f"{folder}/offsets/{batch}")
    # The last line has the first offset that was not read yet.
    last_line = plan["Body"].read().decode().strip().splitlines()[-1]
    return batch, json.loads(last_line)[TOPIC]


def read_topic(spark: SparkSession, ends: dict[str, int]) -> DataFrame:
    return (
        spark.read.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
        .option("subscribe", TOPIC)
        .option("endingOffsets", json.dumps({TOPIC: ends}))
        .load()
        .select(
            *PLACE,
            sf.col("value").alias("payload"),
            sf.col("timestamp").alias("kafka_timestamp"),
        )
    )


def read_lake(spark: SparkSession, s3, target: Target) -> DataFrame:
    keys = list_keys(s3, target.bucket, f"{target.prefix}/")
    if not keys:
        schema = "partition int, offset long, payload binary, kafka_timestamp timestamp"
        return spark.createDataFrame([], schema)
    folder = sf.regexp_extract(sf.input_file_name(), f"{target.partition}=([0-9-]+)", 1)
    files = spark.read.parquet(*[f"s3a://{target.bucket}/{key}" for key in keys])
    return files.withColumn("folder_date", folder)


def up_to(messages: DataFrame, ends: dict[str, int]) -> DataFrame:
    """Leave out what a batch that isn't finished has written."""
    places = [f"(partition = {part} AND offset < {end})" for part, end in ends.items()]
    return messages.where(" OR ".join(places))


def list_keys(s3, bucket: str, prefix: str) -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    return [item["Key"] for page in pages for item in page.get("Contents", [])]


if __name__ == "__main__":
    main()
