"""Reading and replacing Parquet objects in the lake."""

import uuid

import boto3
from pyspark.sql import DataFrame, SparkSession

LAKE = "urban-green-lake"
CONTROL = "urban-green-control"
s3 = boto3.client(
    "s3", endpoint_url="http://minio-data-lake:9000", region_name="us-east-1"
)


def list_keys(bucket: str, prefix: str) -> list[str]:
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    return [item["Key"] for page in pages for item in page.get("Contents", [])]


def clear_staging() -> None:
    """Remove leftover sensor-reading staging objects."""
    prefix = "staging/sensor_readings/"
    keys = list_keys(CONTROL, prefix)

    for start in range(0, len(keys), 1000):
        s3.delete_objects(
            Bucket=CONTROL,
            Delete={
                "Objects": [{"Key": key} for key in keys[start : start + 1000]],
                "Quiet": True,
            },
        )


def read_existing(
    spark: SparkSession, root: str, column: str, values: list, filename: str
) -> DataFrame | None:
    """Read the published objects of the given partitions, if any."""
    wanted = {f"{root}/{column}={value}/{filename}" for value in values}
    found = wanted.intersection(list_keys(LAKE, f"{root}/"))
    if not found:
        return None
    return spark.read.parquet(*[f"s3a://{LAKE}/{key}" for key in sorted(found)])


def publish(df: DataFrame, root: str, column: str, filename: str) -> None:
    """Replace one object in each partition found in the DataFrame."""
    staging = f"staging/sensor_readings/{uuid.uuid4().hex}/"
    (
        df.repartition(column)
        .write.partitionBy(column)
        .parquet(f"s3a://{CONTROL}/{staging}")
    )

    staged = list_keys(CONTROL, staging)
    for key in staged:
        if key.endswith(".parquet"):
            partition = key.removeprefix(staging).split("/")[0]
            s3.copy_object(
                Bucket=LAKE,
                Key=f"{root}/{partition}/{filename}",
                CopySource={"Bucket": CONTROL, "Key": key},
            )
    for key in staged:
        s3.delete_object(Bucket=CONTROL, Key=key)
