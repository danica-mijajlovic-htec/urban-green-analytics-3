"""Reads and replaces days of a dataset in the data lake.

A day is one Parquet file with a fixed name. Spark can't choose the
name of a file, so it writes to a temporary place and the finished
file is then copied over the old one, as docs/data-lake.md describes.
"""

from dataclasses import dataclass
from datetime import date
from uuid import uuid4

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as sf

LAKE = "urban-green-lake"
CONTROL = "urban-green-control"


@dataclass(frozen=True)
class Dataset:
    """Where a dataset is and what a row of it looks like."""

    prefix: str
    day_column: str
    day_expression: str
    file_name: str
    staging: str
    schema: str

    def day_key(self, day: date) -> str:
        return f"{self.prefix}/{self.day_column}={day}/{self.file_name}"


SOURCE_SCHEMA = (
    "payload binary, kafka_timestamp timestamp, topic string, "
    "partition int, offset bigint"
)

READINGS = Dataset(
    prefix="raw/kafka/sensor_readings",
    day_column="recorded_date",
    day_expression="to_date(timestamp_seconds(recorded_at))",
    file_name="readings.parquet",
    staging="staging/sensor_readings/readings",
    schema="event_id string, serial_number string, recorded_at bigint, "
    f"value double, {SOURCE_SCHEMA}",
)
QUARANTINE = Dataset(
    prefix="quarantine/kafka/sensor_readings",
    day_column="kafka_date",
    day_expression="to_date(kafka_timestamp)",
    file_name="messages.parquet",
    staging="staging/sensor_readings/quarantine",
    schema=f"{SOURCE_SCHEMA}, error string",
)


class Lake:
    def __init__(self, spark: SparkSession, s3) -> None:
        self.spark = spark
        self.s3 = s3

    def read_days(self, dataset: Dataset, days: list[date]) -> DataFrame:
        """The rows already stored for these days."""
        published = set(self._list_keys(LAKE, f"{dataset.prefix}/"))
        keys = [dataset.day_key(day) for day in days]
        paths = [f"s3a://{LAKE}/{key}" for key in keys if key in published]
        if not paths:
            rows = self.spark.createDataFrame([], dataset.schema)
        else:
            rows = self.spark.read.schema(dataset.schema).parquet(*paths)
        # The day is in the name of the folder and not in the file.
        return rows.withColumn(dataset.day_column, sf.expr(dataset.day_expression))

    def replace_days(self, dataset: Dataset, rows: DataFrame, batch_id: int) -> None:
        """Replaces every day that the rows belong to."""
        staging = f"{dataset.staging}/{batch_id}/{uuid4()}"
        # All rows of a day go to the same task, so a day is one file.
        (
            rows.repartition(dataset.day_column)
            .sortWithinPartitions(dataset.day_column, "partition", "offset")
            .write.partitionBy(dataset.day_column)
            .parquet(f"s3a://{CONTROL}/{staging}")
        )
        files = {}
        for key in self._list_keys(CONTROL, f"{staging}/"):
            if not key.endswith(".parquet"):
                continue
            day_folder = key.split("/")[-2]
            if day_folder in files:
                raise RuntimeError(f"More than one file for {day_folder}")
            files[day_folder] = key
        for day_folder, key in files.items():
            self.s3.copy_object(
                Bucket=LAKE,
                Key=f"{dataset.prefix}/{day_folder}/{dataset.file_name}",
                CopySource={"Bucket": CONTROL, "Key": key},
            )
        self._delete(CONTROL, f"{staging}/")

    def clear_staging(self) -> None:
        """Removes what an interrupted run left behind."""
        for dataset in (READINGS, QUARANTINE):
            self._delete(CONTROL, f"{dataset.staging}/")

    def _list_keys(self, bucket: str, prefix: str) -> list[str]:
        pages = self.s3.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix
        )
        return [item["Key"] for page in pages for item in page.get("Contents", [])]

    def _delete(self, bucket: str, prefix: str) -> None:
        for key in self._list_keys(bucket, prefix):
            self.s3.delete_object(Bucket=bucket, Key=key)
