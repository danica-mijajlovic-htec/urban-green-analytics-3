"""Verify exactly-once ingestion up to the last committed batch."""

import json

import boto3
from botocore.config import Config
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf

BOOTSTRAP_SERVERS = "kafka:9092"
TOPIC = "sensor-readings"

BUCKET = "urban-green-lake"
CONTROL_BUCKET = "urban-green-control"
CHECKPOINT = "checkpoints/sensor_readings/stream"

RAW_PREFIX = "raw/kafka/sensor_readings/"
QUARANTINE_PREFIX = "quarantine/kafka/sensor_readings/"

COLUMNS = [
    "topic",
    "partition",
    "offset",
    "kafka_timestamp",
    "payload",
]


def committed_offsets(s3) -> tuple[int, dict]:
    """Read the Kafka offsets of the last completed batch."""
    prefix = f"{CHECKPOINT}/commits/"
    paginator = s3.get_paginator("list_objects_v2")

    batch_ids = []

    for page in paginator.paginate(
        Bucket=CONTROL_BUCKET,
        Prefix=prefix,
    ):
        for item in page.get("Contents", []):
            name = item["Key"].rsplit("/", 1)[-1]

            if name.isdigit():
                batch_ids.append(int(name))

    if not batch_ids:
        raise RuntimeError("No committed streaming batch found")

    batch_id = max(batch_ids)

    response = s3.get_object(
        Bucket=CONTROL_BUCKET,
        Key=f"{CHECKPOINT}/offsets/{batch_id}",
    )

    lines = response["Body"].read().decode("utf-8").splitlines()

    if len(lines) != 3 or lines[0] != "v1":
        raise RuntimeError("Unexpected checkpoint offset format")

    offsets = json.loads(lines[2])

    if TOPIC not in offsets:
        raise RuntimeError("Topic offsets not found in checkpoint")

    return batch_id, offsets


def parquet_paths(s3, prefix: str) -> list[str]:
    """List published Parquet objects."""
    paginator = s3.get_paginator("list_objects_v2")

    return [
        f"s3a://{BUCKET}/{item['Key']}"
        for page in paginator.paginate(
            Bucket=BUCKET,
            Prefix=prefix,
        )
        for item in page.get("Contents", [])
        if item["Key"].endswith(".parquet")
    ]


def committed_range(actual: DataFrame, offsets: dict) -> DataFrame:
    """Keep lake rows within the last committed Kafka offsets."""
    boundaries = actual.sparkSession.createDataFrame(
        [
            (TOPIC, int(partition), end_offset)
            for partition, end_offset in offsets[TOPIC].items()
        ],
        ["topic", "partition", "end_offset"],
    )

    return (
        actual.join(
            sf.broadcast(boundaries),
            ["topic", "partition"],
            "left",
        )
        .where(
            sf.col("end_offset").isNull()
            | sf.col("offset").isNull()
            | (sf.col("offset") < sf.col("end_offset"))
        )
        .select(*COLUMNS)
    )


def compare(expected: DataFrame, actual: DataFrame) -> dict[str, int]:
    """Compare Kafka messages and published lake rows."""
    expected = expected.select(*COLUMNS)
    actual = actual.select(*COLUMNS)

    return {
        "kafka_count": expected.count(),
        "lake_count": actual.count(),
        "missing": expected.exceptAll(actual).count(),
        "unexpected": actual.exceptAll(expected).count(),
        "duplicates": (
            actual.groupBy("topic", "partition", "offset")
            .count()
            .where("count > 1")
            .count()
        ),
    }


def main() -> None:
    spark = (
        SparkSession.builder.appName("verify-sensor-stream")
        .config("spark.cores.max", "1")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )

    try:
        conf = spark.sparkContext.getConf()

        s3 = boto3.client(
            "s3",
            endpoint_url=conf.get("spark.hadoop.fs.s3a.endpoint"),
            region_name=conf.get("spark.hadoop.fs.s3a.endpoint.region"),
            config=Config(s3={"addressing_style": "path"}),
        )

        batch_id, offsets = committed_offsets(s3)

        print(f"Last committed batch: {batch_id}")
        print(f"Ending offsets: {json.dumps(offsets)}")

        expected = (
            spark.read.format("kafka")
            .option("kafka.bootstrap.servers", BOOTSTRAP_SERVERS)
            .option("subscribe", TOPIC)
            .option("startingOffsets", "earliest")
            .option("endingOffsets", json.dumps(offsets))
            .option("failOnDataLoss", "true")
            .load()
            .withColumnRenamed("timestamp", "kafka_timestamp")
            .withColumnRenamed("value", "payload")
            .select(*COLUMNS)
            .persist()
        )

        actual = expected.limit(0)

        for prefix in (RAW_PREFIX, QUARANTINE_PREFIX):
            paths = parquet_paths(s3, prefix)

            if paths:
                rows = (
                    spark.read.option("recursiveFileLookup", "true")
                    .parquet(*paths)
                    .select(*COLUMNS)
                )

                actual = actual.unionByName(rows)

        actual = committed_range(actual, offsets).persist()
        result = compare(expected, actual)

        print(f"Committed Kafka messages: {result['kafka_count']}")
        print(f"Lake messages in committed range: {result['lake_count']}")
        print(f"Missing rows: {result['missing']}")
        print(f"Unexpected rows: {result['unexpected']}")
        print(f"Duplicate Kafka positions: {result['duplicates']}")

        if (
            result["kafka_count"] != result["lake_count"]
            or result["missing"]
            or result["unexpected"]
            or result["duplicates"]
        ):
            raise RuntimeError("Exactly-once verification failed")

        print("Exactly-once verification passed")

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
