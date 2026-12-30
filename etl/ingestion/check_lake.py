"""Check that every message on the topic is in the lake exactly once."""

import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf

BUCKET = "urban-green-lake"
PREFIXES = ("raw/kafka/sensor_readings/", "quarantine/kafka/sensor_readings/")
PLACE = ["partition", "offset"]


def compare(kafka: DataFrame, lake: DataFrame) -> dict[str, int]:
    """Match messages by their place in Kafka and count the problems.

    A message after the last one in the lake is waiting for the next
    batch. A message before it that isn't in the lake is lost.
    """

    sent = kafka.select(*PLACE, sf.xxhash64("payload").alias("sent"))
    stored = lake.groupBy(*PLACE).agg(
        sf.count("*").alias("copies"), sf.first(sf.xxhash64("payload")).alias("stored")
    )
    last = lake.groupBy("partition").agg(sf.max("offset").alias("last"))
    both = sent.join(stored, PLACE, "left").join(
        sf.broadcast(last), "partition", "left"
    )

    absent = sf.col("copies").isNull()
    waiting = absent & (sf.col("offset") > sf.coalesce("last", sf.lit(-1)))
    counts = {
        "on the topic": sf.lit(True),
        "in the lake once": sf.col("copies") == 1,
        "waiting": waiting,
        "lost": absent & ~waiting,
        "more than once": sf.col("copies") > 1,
        "changed": sf.col("sent") != sf.col("stored"),
    }
    row = both.select(
        *[sf.count_if(condition).alias(name) for name, condition in counts.items()]
    ).first()

    return row.asDict()


def main() -> None:
    from stream import BOOTSTRAP_SERVERS, s3_client

    spark = (
        SparkSession.builder.appName("check-lake")
        .config("spark.cores.max", "1")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")

    pages = s3_client(spark).get_paginator("list_objects_v2")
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
    result = compare(kafka, lake)
    spark.stop()

    for name, count in result.items():
        print(f"{name:<17}{count:>10,}")
    if result["lost"] or result["more than once"] or result["changed"]:
        sys.exit("FAILED")
    print("OK" if not result["waiting"] else "OK so far, some messages are waiting")


if __name__ == "__main__":
    main()
