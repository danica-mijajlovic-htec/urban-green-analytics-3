from dataclasses import dataclass

from parsing import SOURCE_COLUMNS, to_quarantine, to_readings
from pyspark.sql import DataFrame
from pyspark.sql import functions as sf


@dataclass(frozen=True)
class Target:
    prefix: str
    staging_prefix: str
    partition: str
    filename: str
    bucket: str = "urban-green-lake"
    staging_bucket: str = "urban-green-control"


READINGS = Target(
    prefix="raw/kafka/sensor_readings",
    staging_prefix="staging/sensor_readings/raw",
    partition="recorded_date",
    filename="readings.parquet",
)
QUARANTINE = Target(
    prefix="quarantine/kafka/sensor_readings",
    staging_prefix="staging/sensor_readings/quarantine",
    partition="kafka_date",
    filename="messages.parquet",
)


# A message's place in Kafka. The payload and time guard against offsets
# being reused when a topic is created again.
MESSAGE_KEY = [*SOURCE_COLUMNS, "payload"]


def process_batch(parsed: DataFrame, s3, root: str = "s3a://") -> None:
    """Merge one batch into the lake. Running it again adds nothing."""
    outputs = ((to_readings(parsed), READINGS), (to_quarantine(parsed), QUARANTINE))
    for incoming, target in outputs:
        published = read_published(incoming, target, s3, root)
        merged = published.unionByName(incoming).dropDuplicates(MESSAGE_KEY)
        replace(merged, target, s3, root)


def clear_staging(s3) -> None:
    """Remove what an interrupted run left behind."""
    for target in (READINGS, QUARANTINE):
        folder = f"{target.staging_prefix}/"
        for key in _list_keys(s3, target.staging_bucket, folder):
            s3.delete_object(Bucket=target.staging_bucket, Key=key)


def read_published(incoming: DataFrame, target: Target, s3, root: str) -> DataFrame:
    """Read the files already published for the dates in this batch."""
    paths = []
    for day in _days(incoming, target):
        key = _key(target, day)
        if key in _list_keys(s3, target.bucket, key):
            paths.append(f"{root}{target.bucket}/{key}")
    if not paths:
        return incoming.limit(0)
    # No basePath: Spark would look up a folder the policy denies.
    folder_date = sf.regexp_extract(
        sf.input_file_name(), f"{target.partition}=([0-9-]+)/", 1
    )
    files = incoming.sparkSession.read.parquet(*paths)
    return files.withColumn(target.partition, folder_date.cast("date"))


def replace(rows: DataFrame, target: Target, s3, root: str) -> None:
    """Write one file per date to staging, then copy each into place."""
    days = _days(rows, target)
    if not days:
        return
    staging = f"{root}{target.staging_bucket}/{target.staging_prefix}"
    writer = rows.repartition(target.partition).write.mode("overwrite")
    writer.partitionBy(target.partition).parquet(staging)

    for day in days:
        folder = f"{target.staging_prefix}/{target.partition}={day}/"
        keys = _list_keys(s3, target.staging_bucket, folder)
        [staged] = [key for key in keys if key.endswith(".parquet")]
        s3.copy_object(
            Bucket=target.bucket,
            Key=_key(target, day),
            CopySource={"Bucket": target.staging_bucket, "Key": staged},
        )
        s3.delete_object(Bucket=target.staging_bucket, Key=staged)


def _days(rows: DataFrame, target: Target) -> list:
    return [row[0] for row in rows.select(target.partition).distinct().collect()]


def _key(target: Target, day) -> str:
    return f"{target.prefix}/{target.partition}={day}/{target.filename}"


def _list_keys(s3, bucket: str, prefix: str) -> list[str]:
    response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
    return [item["Key"] for item in response.get("Contents", [])]
