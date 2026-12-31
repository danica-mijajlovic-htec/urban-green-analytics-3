"""Check that every message on the topic is in the lake exactly once.

Only messages up to the last finished batch are compared, so the check
can run while the stream and the simulator are running.
With --late-since EPOCH it also reports how late readings recorded
from that time on reached the topic.
"""

import argparse
import json
import sys
from functools import reduce
from operator import or_
from urllib.parse import urlparse

from parsing import from_kafka
from publish import QUARANTINE, READINGS, Target
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf
from stream import BOOTSTRAP_SERVERS, CHECKPOINT, s3_client

TOPIC = "sensor-readings"
# A message's address in Kafka. It must appear once in the whole lake.
ADDRESS = ["topic", "partition", "offset"]
# The address and the content, to match a lake row with its message.
MESSAGE = [*ADDRESS, "kafka_timestamp", "payload"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--late-since", type=int, metavar="EPOCH")
    args = parser.parse_args()
    spark = (
        SparkSession.builder.appName("check-exactly-once")
        .config("spark.cores.max", "1")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.ui.showConsoleProgress", "true")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    s3 = s3_client(spark)
    # Read before the lake: everything below these offsets is published.
    ends = committed_offsets(s3)

    records = (
        spark.read.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
        .option("subscribe", TOPIC)
        .option("startingOffsets", "earliest")
        .option("endingOffsets", ends)
        .load()
    )
    topic = from_kafka(records).select(MESSAGE).persist()

    print("1/3 Listing the lake files...", flush=True)
    readings = read_lake(spark, s3, READINGS)
    if readings is None:
        sys.exit("The lake has no readings.")

    # Cached, because the stream can replace a file during the check.
    readings = up_to(readings, ends).persist()
    lake = readings.select(MESSAGE)
    quarantine = read_lake(spark, s3, QUARANTINE)
    quarantined = 0

    if quarantine is not None:
        quarantine = up_to(quarantine, ends).persist()
        quarantined = quarantine.count()
        lake = lake.unionByName(quarantine.select(MESSAGE))

    lake = lake.persist()

    print("2/3 Reading the topic and the lake...", flush=True)
    in_lake = lake.count()
    on_topic = topic.count()

    print("3/3 Comparing...", flush=True)
    missing, extra, duplicated = compare(topic, lake)

    # Readings sent to the topic more than once. This is expected.
    sent_twice = readings.groupBy("event_id").count().where("count > 1").count()

    print(f"compared up to offsets:  {ends}")
    print(f"messages on the topic:   {on_topic}")
    print(f"rows in the lake:        {in_lake} ({quarantined} quarantined)")
    print(f"missing from the lake:   {missing}")
    print(f"in the lake, not topic:  {extra}")
    print(f"offsets written twice:   {duplicated}")
    print(f"event_ids sent twice:    {sent_twice}")

    if args.late_since is not None:
        report_late(readings, args.late_since)

    passed = missing == extra == duplicated == 0
    print("PASS" if passed else "FAIL")
    sys.exit(0 if passed else 1)


def committed_offsets(s3) -> str:
    """Return where the last finished batch ends, as Kafka JSON."""
    location = urlparse(CHECKPOINT)
    bucket, prefix = location.netloc, location.path.lstrip("/")
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket=bucket, Prefix=f"{prefix}/commits/"
    )
    names = [
        item["Key"].rsplit("/", 1)[-1]
        for page in pages
        for item in page.get("Contents", [])
    ]
    batches = [int(name) for name in names if name.isdigit()]
    if not batches:
        sys.exit("The stream has not finished a batch yet.")

    log = s3.get_object(Bucket=bucket, Key=f"{prefix}/offsets/{max(batches)}")
    # The last line of the file holds the offsets of the source.
    return log["Body"].read().decode().strip().splitlines()[-1]


def up_to(rows: DataFrame, ends: str) -> DataFrame:
    """Keep the rows below the end offset of their partition."""
    below = [
        (sf.col("partition") == int(partition)) & (sf.col("offset") < end)
        for partition, end in json.loads(ends)[TOPIC].items()
    ]
    return rows.where(reduce(or_, below))


def compare(topic: DataFrame, lake: DataFrame) -> tuple[int, int, int]:
    """Count missing messages, extra rows and offsets written twice."""
    missing = topic.join(lake, MESSAGE, "left_anti").count()
    extra = lake.join(topic, MESSAGE, "left_anti").count()
    twice = lake.groupBy(ADDRESS).count().where(sf.col("count") > 1)
    return missing, extra, twice.count()


def report_late(readings: DataFrame, since: int) -> None:
    """Print how many readings arrived late and the longest delay."""
    delay = sf.unix_timestamp("kafka_timestamp") - sf.col("recorded_at")
    late = readings.where(sf.col("recorded_at") >= since).select(
        (delay / 60).alias("minutes")
    )

    result = (
        late.where("minutes >= 1")
        .agg(
            sf.count("*").alias("count"),
            sf.max("minutes").alias("longest"),
        )
        .first()
    )

    count = result["count"] if result else 0
    longest = result["longest"] if result else 0

    print(f"late readings in lake:   {count}")
    print(f"longest delay (minutes): {round(longest or 0, 1)}")


def read_lake(spark: SparkSession, s3, target: Target) -> DataFrame | None:
    """Read the published files of a dataset, None if there are none."""
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket=target.bucket, Prefix=f"{target.prefix}/"
    )
    paths = [
        f"s3a://{target.bucket}/{item['Key']}"
        for page in pages
        for item in page.get("Contents", [])
        if item["Key"].endswith(".parquet")
    ]
    return spark.read.parquet(*paths) if paths else None


if __name__ == "__main__":
    main()
