"""Check that every message on the topic is in the lake exactly once."""

import json
import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf

BUCKET = "urban-green-lake"
PREFIXES = ("raw/kafka/sensor_readings/", "quarantine/kafka/sensor_readings/")
CONTROL_BUCKET = "urban-green-control"
CHECKPOINT = "checkpoints/sensor_readings/stream/"
PLACE = ["partition", "offset"]


def read_offsets(plan: str) -> dict[int, int]:
    """Where a batch ends in each partition, from its offsets file."""
    [ends] = json.loads(plan.splitlines()[-1]).values()
    return {int(partition): end for partition, end in ends.items()}


def last_finished_batch(s3) -> dict[int, int]:
    """Where the last batch that is done ends in each partition."""
    pages = s3.get_paginator("list_objects_v2").paginate(
        Bucket=CONTROL_BUCKET, Prefix=f"{CHECKPOINT}commits/"
    )
    names = [
        item["Key"].rsplit("/", 1)[-1]
        for page in pages
        for item in page.get("Contents", [])
    ]
    batches = [int(name) for name in names if name.isdigit()]
    if not batches:
        sys.exit("No batch is done yet.")
    plan = s3.get_object(
        Bucket=CONTROL_BUCKET, Key=f"{CHECKPOINT}offsets/{max(batches)}"
    )
    return read_offsets(plan["Body"].read().decode())


def compare(kafka: DataFrame, lake: DataFrame, ends: dict[int, int]) -> dict[str, int]:
    """Match messages by their place in Kafka and count the problems.

    `ends` says where the last finished batch ends in each partition.
    Messages from there on are waiting, even if a batch is writing them.
    """
    sent = kafka.select(*PLACE, sf.xxhash64("payload").alias("sent"))
    stored = lake.groupBy(*PLACE).agg(
        sf.count("*").alias("copies"),
        sf.first(sf.xxhash64("payload")).alias("stored"),
    )
    both = sent.join(stored, PLACE, "left")

    end = sf.create_map(*[sf.lit(n) for pair in ends.items() for n in pair])
    done = sf.col("offset") < sf.coalesce(
        sf.try_element_at(end, sf.col("partition")), sf.lit(0)
    )
    counts = {
        "on the topic": sf.lit(True),
        "waiting": ~done,
        "in the lake once": done & (sf.col("copies") == 1),
        "lost": done & sf.col("copies").isNull(),
        "more than once": done & (sf.col("copies") > 1),
        "changed": done & (sf.col("sent") != sf.col("stored")),
    }
    row = both.select(
        *[sf.count_if(condition).alias(name) for name, condition in counts.items()]
    ).first()
    return row.asDict()


def main() -> None:
    # Only needed here, so that the tests run without boto3.
    from stream import BOOTSTRAP_SERVERS, s3_client

    spark = (
        SparkSession.builder.appName("check-lake")
        .config("spark.cores.max", "1")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")

    s3 = s3_client(spark)
    # Before the files, so that they hold at least these messages.
    ends = last_finished_batch(s3)
    # Our key can't open the dataset's folder, so list the files in it.
    pages = s3.get_paginator("list_objects_v2")
    files = [
        f"s3a://{BUCKET}/{item['Key']}"
        for prefix in PREFIXES
        for page in pages.paginate(Bucket=BUCKET, Prefix=prefix)
        for item in page.get("Contents", [])
        if item["Key"].endswith(".parquet")
    ]
    if not files:
        sys.exit("The lake has no readings yet.")
    columns = "partition INT, offset BIGINT, payload BINARY"
    lake = spark.read.schema(columns).parquet(*files)
    kafka = (
        spark.read.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
        .option("subscribe", "sensor-readings")
        .load()
        .select("partition", "offset", sf.col("value").alias("payload"))
    )
    result = compare(kafka, lake, ends)
    spark.stop()

    for name, count in result.items():
        print(f"{name:<17}{count:>10,}")
    if result["lost"] or result["more than once"] or result["changed"]:
        sys.exit("FAILED")
    print(f"OK up to the last finished batch, {result['waiting']:,} messages waiting")


if __name__ == "__main__":
    main()
